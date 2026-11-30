"""Install already-reproduced geometry correction after native verification."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
path=ROOT/'dragonlens/obs_ready.py';code=path.read_text(encoding='utf-8')
candidate=(ROOT/'tools/dev/geometry_candidate248.py').read_text(encoding='utf-8')
functions=candidate[candidate.index('def geometry_error'):]
functions=functions.replace("return ObsError('OBS geometry: '+reason+'. Cancel and review a new setup plan.')", "return ObsError(key='error_geometry',reason=reason)")
start=code.index('def overlay_transform(');end=code.index('\n\nclass SetupSession:',start)
code=code[:start]+functions.rstrip()+code[end:]
code=code.replace('from .streamer import render_delay_parts','from .streamer import render_delay_parts,raster_mapping')
needle='    def execute(self, plan, game, output):'
methods='''    def capture_dimensions(self,scene,item,size):
        for attempt in range(5):
            self.check_cancel()
            actual=self.client.request('GetSceneItemTransform',sceneName=scene,sceneItemId=item)['sceneItemTransform']
            got=(actual.get('sourceWidth',0),actual.get('sourceHeight',0))
            if min(got)>0:
                if got!=tuple(size):raise geometry_error('capture size '+str(got)+' != '+str(tuple(size)))
                return actual
            if attempt<4:time.sleep(.55) # bounded source initialization,worker only
        raise geometry_error('capture remained zero-sized after initialization')

    def verify_transform(self,actual,expected):
        for key in ('positionX','positionY','scaleX','scaleY','rotation','alignment','cropLeft','cropTop','cropRight','cropBottom','boundsType'):
            if key not in actual:raise geometry_error('missing readback '+key)
            value=actual[key];wanted=expected[key]
            if isinstance(wanted,(int,float)):
                tolerance=1e-5 if key.startswith('scale') else .01
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value-wanted)>tolerance:
                    raise geometry_error('stale transform '+key)
            elif value!=wanted:raise geometry_error('stale transform '+key)

'''
code=code.replace(needle,methods+needle)
code=code.replace('import logging\n','import logging\nimport math\n')
code=code.replace("        state = self.check()\n        if plan['collection']", "        rectangle,crop=overlay_transform(plan,game,output) # validate reviewed sizes before any mutation\n        state = self.check()\n        if plan['collection']")
begin=code.index('            # One common coordinate system for the game and the nested overlay scene.')
finish=code.index("            if applied_delay(self.client)!=plan['latency']",begin)
replacement='''            game_transform=fit_game_transform(plan,game)
            output_scale=rectangle[2]/(output.rect[2]-crop['cropLeft']-crop['cropRight'])
            output_transform=dict(neutral_transform(rectangle[0],rectangle[1],output_scale),**crop)
            nested_transform=neutral_transform()
            def place(scene,item,transform):
                self.step(self.tr('place',name=scene),'SetSceneItemTransform',sceneName=scene,sceneItemId=item,sceneItemTransform=transform)
            place(GAME_SCENE,game_item,game_transform)
            place(OVERLAY_SCENE,output_item,output_transform)
            nested=self.step(self.tr('nest'),'CreateSceneItem',created=self.tr('created_nested'),sceneName=GAME_SCENE,sourceName=OVERLAY_SCENE,sceneItemEnabled=True)['sceneItemId']
            place(GAME_SCENE,nested,nested_transform)
            self.step(self.tr('z_order'),'SetSceneItemIndex',sceneName=GAME_SCENE,sceneItemId=nested,sceneItemIndex=1)
            self.step(self.tr('activate_game'),'SetCurrentProgramScene',sceneName=GAME_SCENE)
            # Window Capture initializes only when showing. Validate real source
            # and raster sizes/transforms after activating the NEW reviewed scene.
            observed_game=self.capture_dimensions(GAME_SCENE,game_item,game.rect[2:])
            observed_output=self.capture_dimensions(OVERLAY_SCENE,output_item,output.rect[2:])
            observed_nested=self.capture_dimensions(GAME_SCENE,nested,(plan['width'],plan['height']))
            for actual,expected in ((observed_game,game_transform),(observed_output,output_transform),(observed_nested,nested_transform)):
                self.verify_transform(actual,expected)
            actual_rect,actual_crop=overlay_transform(dict(plan,game_transform=observed_game,nested_transform=observed_nested),game,output)
            if actual_crop!=crop or any(abs(a-b)>.02 for a,b in zip(actual_rect,rectangle)):raise geometry_error('effective mapping differs from reviewed geometry')
            self.geometry=dict(source_size=game.rect[2:],raster_size=output.rect[2:],roi=plan.get('subtitle_rect',plan['output_rect']),game_transform=game_transform,output_transform=output_transform,nested_transform=nested_transform)
            log.info('OBS geometry verified: source=%s raster=%s roi=%s',self.geometry['source_size'],self.geometry['raster_size'],self.geometry['roi'])
'''
code=code[:begin]+replacement+code[finish:]
code=code.replace("            self.progress(self.tr('skip_output'))", "            self.progress(self.tr('skip_output'))\n            return self.geometry")
path.write_text(code,encoding='utf-8')
for language in ('hu','en'):
    path=ROOT/'dragonlens/locales'/(language+'.json');data=json.loads(path.read_text(encoding='utf-8'))
    data['help.obs.ready.error_geometry']=('Az OBS-geometria eltér (%(reason)s). Szakítsd meg, és ellenőrizz egy új beállítási tervet.' if language=='hu' else 'OBS geometry mismatch (%(reason)s). Cancel and review a new setup plan.')
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Installed explicit uniform mapping and bounded source/transform readback')
