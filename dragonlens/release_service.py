"""Bounded anonymous GitHub HTTPS; never imported by the installer helper."""
from pathlib import Path
import json,re,secrets,shutil,threading,time
from urllib.parse import urlsplit
import requests
from email.utils import parsedate_to_datetime
from . import release_config as official
from .update_package import UpdateError,Version,MAX_ZIP,atomic_json,no_reparse,verify_checksum,extract_verified

CDN_HOSTS={'github.com','api.github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}
DAY=86400
def valid_url(url):
    try:
        if not isinstance(url,str) or len(url)>8192 or any(ord(c)<=32 or ord(c)==127 for c in url):raise UpdateError('unsafe_url')
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.hostname not in CDN_HOSTS or parsed.username or parsed.password or parsed.port not in (None,443) or parsed.fragment:raise UpdateError('unsafe_url')
    except (ValueError,AttributeError):raise UpdateError('unsafe_url') from None
    return url

class PublicHTTP:
    def __init__(self):
        self.session=requests.Session();self.session.trust_env=False
        self.session.headers.update({'User-Agent':'DragonLens/'+official.VERSION,'Accept':'application/vnd.github+json','Accept-Encoding':'identity','X-GitHub-Api-Version':'2022-11-28'})
    def fetch(self,url,limit,headers=None,cancel=lambda:False,output=None,progress=lambda n:None):
        valid_url(url);sent=dict(headers or {})
        try:
            for redirect in range(5):
                if cancel():raise UpdateError('cancelled')
                response=self.session.get(url,headers=sent,timeout=(3,8),stream=True,allow_redirects=False)
                if response.status_code in (301,302,303,307,308):
                    next_url=response.headers.get('Location','');response.close();valid_url(next_url)
                    if redirect==4:raise UpdateError('redirect_limit')
                    url=next_url;sent={};continue
                code=response.status_code;response_headers=dict(response.headers)
                if code in (304,404):response.close();return code,response_headers,b''
                if code!=200:response.close();return code,response_headers,b''
                declared=response.headers.get('Content-Length')
                if declared and (not declared.isdigit() or int(declared)>limit):response.close();raise UpdateError('download_limit')
                data=bytearray();total=0;deadline=time.monotonic()+(600 if output else 20)
                try:
                    for chunk in response.iter_content(65536):
                        if cancel():raise UpdateError('cancelled')
                        if time.monotonic()>deadline:raise UpdateError('timeout')
                        total+=len(chunk)
                        if total>limit:raise UpdateError('download_limit')
                        if output:output.write(chunk)
                        else:data.extend(chunk)
                        progress(total)
                    if declared and not response.headers.get('Content-Encoding') and int(declared)!=total:raise UpdateError('truncated_download')
                finally:response.close()
                return code,response_headers,bytes(data)
            raise UpdateError('redirect_limit')
        except requests.Timeout:raise UpdateError('timeout') from None
        except requests.RequestException:raise UpdateError('network') from None
    def close(self):self.session.close()

def retry_delay(headers,now,default=3600):
    value=headers.get('Retry-After','');seconds=default
    try:seconds=int(value) if value.isdigit() else parsedate_to_datetime(value).timestamp()-now
    except (ValueError,TypeError,AttributeError,OverflowError):pass
    try:seconds=max(seconds,float(headers.get('X-RateLimit-Reset',0))-now)
    except (ValueError,TypeError):pass
    return min(DAY,max(60,seconds))

def asset_contract(release):
    try:
        tag=release['tag_name'];version=Version(tag)
        if tag!='v'+version.value or not version.supported:raise UpdateError('invalid_release')
        if release.get('draft') is not False or release.get('prerelease') is not bool(version.pre):raise UpdateError('invalid_release')
        if release.get('html_url')!=official.RELEASES_URL+'/tag/'+tag:raise UpdateError('invalid_release')
        if not isinstance(release.get('id'),int) or release.get('url')!=official.RELEASES_API+'/'+str(release['id']):raise UpdateError('invalid_release')
        filename='DragonLens-'+version.value+'-Windows-x64.zip';wanted={filename,'SHA256SUMS.txt'};found={}
        assets=release['assets']
        if not isinstance(assets,list) or len(assets)>100:raise UpdateError('invalid_release')
        for item in assets:
            if item.get('name') not in wanted:continue
            name=item['name']
            if name in found or type(item.get('size')) is not int or not 0<item['size']<=(MAX_ZIP if name==filename else 128*1024):raise UpdateError('ambiguous_asset')
            expected=official.REPOSITORY_URL+'/releases/download/'+tag+'/'+name
            if item.get('browser_download_url')!=expected or item.get('state')!='uploaded':raise UpdateError('unsafe_url')
            found[name]=dict(name=name,size=item['size'],url=valid_url(expected))
        if found.keys()!=wanted:raise UpdateError('missing_assets')
        body=release.get('body') or ''
        if not isinstance(body,str):raise UpdateError('invalid_release')
        return dict(version=version.value,tag=tag,zip=found[filename],checksum=found['SHA256SUMS.txt'],notes=body[:20000])
    except UpdateError:raise
    except (KeyError,TypeError,AttributeError):raise UpdateError('invalid_release') from None

def choose_release(releases,current,channel):
    if channel not in ('beta','stable') or not isinstance(releases,list):raise UpdateError('invalid_release')
    current=Version(current);supported=[]
    for item in releases:
        if not isinstance(item,dict):raise UpdateError('invalid_release')
        if item.get('draft') is not False:continue
        try:version=Version(item.get('tag_name'))
        except UpdateError:continue
        if not version.supported or version<=current or (channel=='stable' and version.pre):continue
        supported.append((version,item))
    if not supported:return None
    highest=max(v for v,_ in supported);items=[r for v,r in supported if v==highest]
    if len(items)!=1:raise UpdateError('ambiguous_release')
    return asset_contract(items[0])

class ReleaseService:
    def __init__(self,home,http_factory=PublicHTTP,clock=time.time):
        self.home=Path(home);self.folder=self.home/'user_data'
        self.path=self.folder/'update-preferences.json';self.http_factory=http_factory;self.clock=clock
        self.lock=threading.Lock();self.cancel=threading.Event();self.last_manual=-1e30
        self.prefs=dict(enabled=True,channel=official.CHANNEL,last_attempt=0,next_allowed=0,etag='',cached=[])
        self.loaded=False
    def load(self):
        if self.loaded:return
        no_reparse(self.home);self.folder.mkdir(exist_ok=True);no_reparse(self.path)
        if self.path.is_file():
            try:
                if self.path.stat().st_size<=2*1024**2:
                    value=json.loads(self.path.read_text(encoding='utf-8'))
                    for key in ('enabled','channel','last_attempt','next_allowed','etag','cached'):
                        if key in value:self.prefs[key]=value[key]
            except (ValueError,OSError,TypeError):pass
        if type(self.prefs['enabled']) is not bool:self.prefs['enabled']=True
        if self.prefs['channel'] not in ('beta','stable'):self.prefs['channel']=official.CHANNEL
        for name in ('last_attempt','next_allowed'):
            if type(self.prefs[name]) not in (int,float) or not 0<=self.prefs[name]<=self.clock()+2*DAY:self.prefs[name]=0
        if not isinstance(self.prefs['etag'],str) or len(self.prefs['etag'])>256 or any(ord(c)<32 for c in self.prefs['etag']):self.prefs['etag']=''
        if not isinstance(self.prefs['cached'],list):self.prefs['cached']=[]
        self.loaded=True
    def configure(self,enabled,channel):
        from .update_install import Mutex
        with Mutex(self.home,'Check'):
            self.loaded=False;self.load()
            if type(enabled) is not bool or channel not in ('beta','stable'):raise UpdateError('invalid_preferences')
            self.prefs.update(enabled=enabled,channel=channel);self.save()
    def save(self):atomic_json(self.path,self.prefs)
    def check(self,manual=False,busy=False):
        if busy:return dict(status='session_busy')
        if not self.lock.acquire(False):return dict(status='check_busy')
        http=None;process_lock=None
        try:
            from .update_install import Mutex
            process_lock=Mutex(self.home,'Check');process_lock.__enter__()
            self.loaded=False;self.load()
            now=self.clock()
            if now<self.prefs['next_allowed']:return dict(status='rate_limited')
            if manual:
                if now-self.last_manual<30:return dict(status='debounced')
                self.last_manual=now
            elif not self.prefs['enabled'] or now-self.prefs['last_attempt']<DAY:return dict(status='not_due')
            self.prefs['last_attempt']=now;self.save();http=self.http_factory()
            all_releases=[];etag=''
            for page in (1,2):
                url=official.RELEASES_API+f'?per_page=50&page={page}'
                headers={'If-None-Match':self.prefs['etag']} if page==1 and self.prefs['etag'] else {}
                status,response_headers,data=http.fetch(url,2*1024**2,headers=headers,cancel=self.cancel.is_set)
                if status==304:
                    all_releases=self.prefs['cached'];break
                if status==404:return dict(status='no_update')
                if status in (403,429):
                    self.prefs['next_allowed']=now+retry_delay(response_headers,now);self.save();raise UpdateError('http_'+str(status))
                if status>=400 and response_headers.get('Retry-After'):
                    self.prefs['next_allowed']=now+retry_delay(response_headers,now);self.save()
                if status!=200:raise UpdateError('http_'+str(status))
                try:items=json.loads(data)
                except (ValueError,UnicodeError):raise UpdateError('invalid_json') from None
                if not isinstance(items,list) or len(items)>50:raise UpdateError('invalid_release')
                all_releases.extend(items)
                if page==1:etag=response_headers.get('ETag','')
                if len(items)<50:break
                if page==2:return dict(status='incomplete_lookup')
            candidate=choose_release(all_releases,official.VERSION,self.prefs['channel'])
            if etag and len(etag)<=256 and all(ord(c)>=32 for c in etag) and len(json.dumps(all_releases))<1024**2:self.prefs.update(etag=etag,cached=all_releases);self.save()
            return dict(status='available' if candidate else 'no_update',release=candidate)
        except UpdateError as e:return dict(status='check_busy' if e.code=='install_lock' else e.code)
        except OSError:return dict(status='storage_error')
        finally:
            if http:http.close()
            if process_lock and process_lock.handle:process_lock.__exit__(None,None,None)
            self.lock.release()
    def download(self,release,progress=lambda n,total:None,busy=False):
        if busy:raise UpdateError('session_busy')
        if not self.lock.acquire(False):raise UpdateError('check_busy')
        http=None
        try:
            # Revalidate selection; callers cannot feed an arbitrary endpoint.
            version=Version(release['version'])
            if not version.supported or version<=Version(official.VERSION):raise UpdateError('downgrade')
            expected='DragonLens-'+version.value+'-Windows-x64.zip'
            for key,name in (('zip',expected),('checksum','SHA256SUMS.txt')):
                item=release[key]
                if item['name']!=name or item['url']!=official.REPOSITORY_URL+'/releases/download/v'+version.value+'/'+name or type(item['size']) is not int or not 0<item['size']<=(MAX_ZIP if key=='zip' else 128*1024):raise UpdateError('unsafe_url')
            folder=no_reparse(self.home/'.runtime/updates');folder.mkdir(parents=True,exist_ok=True)
            if len(list(folder.iterdir()))>=4:raise UpdateError('staging_limit')
            if shutil.disk_usage(folder).free<release['zip']['size']+64*1024**2:raise UpdateError('disk_space')
            tx=folder/secrets.token_hex(16);tx.mkdir(mode=0o700);archive=tx/(expected+'.part')
            http=self.http_factory()
            status,_,checksum=http.fetch(release['checksum']['url'],128*1024,cancel=self.cancel.is_set)
            if status!=200:raise UpdateError('http_'+str(status))
            with archive.open('xb') as output:
                status,_,_=http.fetch(release['zip']['url'],release['zip']['size'],cancel=self.cancel.is_set,output=output,progress=lambda n:progress(n,release['zip']['size']))
            if status!=200:raise UpdateError('http_'+str(status))
            if archive.stat().st_size!=release['zip']['size']:raise UpdateError('truncated_download')
            verify_checksum(archive,checksum.decode('ascii'),expected)
            return extract_verified(archive,tx/'package',version.value,self.cancel.is_set)
        except (KeyError,TypeError,UnicodeError):raise UpdateError('invalid_release') from None
        finally:
            if http:http.close()
            self.lock.release()
