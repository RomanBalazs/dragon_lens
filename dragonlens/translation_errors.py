"""Sanitized errors and per-signature rate limiting; never stringify HTTP exceptions."""
import logging
import time
import requests

log=logging.getLogger(__name__)

class TranslationError(Exception):
    def __init__(self,provider,endpoint,reason,status=None):
        self.provider=provider; self.endpoint=endpoint; self.reason=reason; self.status=status
        super().__init__(self.safe_message)

    @property
    def safe_message(self):
        return f'{self.provider} / {self.endpoint}: '+(f'HTTP {self.status} – ' if self.status else '')+self.reason

    @property
    def signature(self): return self.provider,self.endpoint,self.status,self.reason


def sanitize(exc,provider,endpoint):
    if isinstance(exc,TranslationError): return exc
    status=getattr(getattr(exc,'response',None),'status_code',None)
    name=type(exc).__name__
    if name=='TooManyRequests': status=429
    reason=({429:'rate_limit',403:'forbidden',401:'unauthorized'}.get(status)
            or ('provider_error' if status and status>=500 else 'http_error') if status else None)
    if reason is None:
        reason='timeout' if isinstance(exc,(requests.Timeout,TimeoutError)) else ('network' if isinstance(exc,requests.ConnectionError) else 'invalid_response')
    return TranslationError(provider,endpoint,reason,status)


class ErrorLimiter:
    def __init__(self,clock=time.monotonic): self.clock=clock; self.items={}
    def report(self,error):
        now=self.clock(); previous=self.items.get(error.signature)
        count=previous[1]+1 if previous else 1
        emit=not previous or now-previous[0]>=60
        stamp=now if emit else previous[0]
        self.items[error.signature]=(stamp,count)
        if emit: log.warning('%s%s',error.safe_message, f' · repeated {count} times' if count>1 else '')
        return count,emit
