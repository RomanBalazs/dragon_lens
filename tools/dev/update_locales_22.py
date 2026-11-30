from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]
en={'capture_window':'Window (recommended, clean cover)','capture_monitor':'Monitor (any rectangle)',
'choose_window':'Choose a visible window…','game_style_enabled':'Use game style','style_size_ratio':'Game font size ratio',
'reset_game_style':'Reset to game style','mode_changed':'Capture mode changed: {mode}',
'capture_guard_slow':'Covering is slow on this monitor. Switch to Window mode for clean cover, or disable covering.',
'capture_guard_failed':'A clean monitor frame could not be confirmed. Switch to Window mode or disable covering.',
'overlay_feedback':'Overlay feedback detected. The affected overlay is hidden; choose Window mode or disable covering.',
'no_line_bounds':'No reliable OCR line bounds; covering is hidden for this region.',
'stage_capture':'Capture','stage_ocr':'OCR','stage_stability':'Stability wait','stage_translation':'Translation','stage_render':'Rendering',
'badge_slow':'SLOW · NOT GUARANTEED','sample_interval':'Sampling interval (s)','experimental_single_frame':'Experimental: allow one-frame stability (N=1)',
'stability_frames':'Stable samples','beside_hint':'Window mode always covers at 100% opacity. Monitor non-cover mode is a manual choice; slow hiding never changes it automatically.'}
hu={'capture_window':'Ablak (ajánlott, tiszta takarás)','capture_monitor':'Monitor (bármely téglalap)',
'choose_window':'Válassz futó ablakot…','game_style_enabled':'Játék stílusának átvétele','style_size_ratio':'Játék betűméretének aránya',
'reset_game_style':'Visszaállítás játékstílusra','mode_changed':'Rögzítési mód váltva: {mode}',
'capture_guard_slow':'A takarás lassú ezen a monitoron. Válts Ablak módra a tiszta takarásért, vagy kapcsold ki a takarást.',
'capture_guard_failed':'Nem igazolható a tiszta monitor-képkocka. Válts Ablak módra, vagy kapcsold ki a takarást.',
'overlay_feedback':'Az OCR visszaolvasta a fordítást. Az érintett overlay elrejtve; válts Ablak módra, vagy kapcsold ki a takarást.',
'no_line_bounds':'Nincs megbízható OCR-sorhatár; ezen a régión a takarás nem jelenik meg.',
'stage_capture':'Rögzítés','stage_ocr':'OCR','stage_stability':'Stabilizálás-várakozás','stage_translation':'Fordítás','stage_render':'Kirajzolás',
'badge_slow':'LASSÚ · NEM GARANTÁLT','sample_interval':'Mintavételi időköz (s)',
'experimental_single_frame':'Kísérleti: egyetlen stabil minta engedélyezése (N=1)','stability_frames':'Stabil minták',
'beside_hint':'Ablak módban mindig 100%-os a takarás. Monitor módban a Nem takar kézi választás; a lassú rejtés nem váltja át automatikusan.'}
core={'de':('Fenster (empfohlen, saubere Abdeckung)','Monitor (beliebiges Rechteck)','Spielstil übernehmen'),
'fr':('Fenêtre (recommandé, masquage propre)','Écran (rectangle libre)','Reprendre le style du jeu'),
'es':('Ventana (recomendado, cobertura limpia)','Monitor (cualquier rectángulo)','Usar estilo del juego'),
'pt':('Janela (recomendado, cobertura limpa)','Monitor (qualquer retângulo)','Usar estilo do jogo'),
'ru':('Окно (рекомендуется, чистое перекрытие)','Монитор (любая область)','Использовать стиль игры'),
'zh':('窗口（推荐，干净覆盖）','显示器（任意矩形）','使用游戏样式'),
'ja':('ウィンドウ（推奨、クリーンな被覆）','モニター（任意の矩形）','ゲームのスタイルを使用'),
'ar':('نافذة (موصى به، تغطية نظيفة)','شاشة (أي مستطيل)','استخدام نمط اللعبة'),
'hi':('विंडो (अनुशंसित, साफ़ आवरण)','मॉनिटर (कोई आयत)','गेम की शैली अपनाएँ')}
for file in (root/'dragonlens/locales').glob('*.json'):
    data=json.loads(file.read_text(encoding='utf-8')); data.update(en)
    if file.stem=='hu': data.update(hu)
    if file.stem in core: data.update(dict(zip(('capture_window','capture_monitor','game_style_enabled'),core[file.stem])))
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
