"""Add the 2.3 native streamer UI translations, without changing existing keys."""
from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]/'dragonlens/locales'
keys=['user','streamer','latency','measuring','recommended','overrun','open_output','obs_help','copy','game','output_size','size_regions','obs_canvas_regions','obs_canvas_1080p','obs_steps']
values={
'hu':[
'Felhasználó','Streamer','L – célkésleltetés','Ajánlott: mérésre vár','Ajánlott: {ms} ms (p95 + 300)','A feldolgozás meghaladja a beállított késleltetést (+{ms} ms)',
'Kimeneti ablak','OBS-segéd','Konfiguráció másolása','Játék','Streamer kimenet mérete','Régiók mérete',
'A kimenetet a kijelölt régiók befoglaló téglalapjához igazítsd az OBS-ben. A régiók közti tér átlátszó; ha a rögzítési mód nem őrzi az alfát, vágd régiónként a kimenetet.',
'A kimenet 1920×1080, a forrás kliens-területének arányos leképezése. Az OBS-ben a teljes játékforráshoz igazítsd. Az üres vászon átlátszó; ellenőrizd az alfa támogatását.',
'1. Ablakrögzítés (Window Capture): válaszd a játék ablakát.\n2. A játékforrás szűrői: Render Delay, összesen L = {latency} ms. Egy szűrő legfeljebb 500 ms: {chain}. A Video Delay (Async) külön szűrő, Ablakrögzítéshez nem ezt használd.\n3. Új Ablakrögzítés: {title}. Tedd a játékforrás fölé; állítsd be a méretét és pozícióját. A kimenetre ne tegyél késleltetést.\n4. Opcionális: Beállítások → Speciális → Stream Delay. Ez nem helyettesíti a játékforrás késleltetését. A játékhangot külön szinkronizáld.\nA program nem módosítja az OBS-t. A kimenet húzással mozgatható, jobb kattintással bezárható.'],
'en':[
'User','Streamer','L – target latency','Recommended: awaiting measurements','Recommended: {ms} ms (p95 + 300)','Processing exceeds the target latency (+{ms} ms)',
'Output window','OBS guide','Copy configuration','Game','Streamer output size','Region bounds',
'Align the output with the bounding rectangle of the selected regions in OBS. Gaps are transparent; crop per region if your capture method does not preserve alpha.',
'The 1920×1080 canvas maps the source client area proportionally. Align it with the entire game source in OBS. Empty canvas is transparent; verify alpha support.',
'1. Window Capture: select the game window.\n2. Game source filters: Render Delay, total L = {latency} ms. Maximum 500 ms per filter: {chain}. Video Delay (Async) is a different filter; do not use it for Window Capture.\n3. Add Window Capture: {title}. Place it above the game source; align its size and position. Do not delay this output.\n4. Optional: Settings → Advanced → Stream Delay. This does not replace the game source delay. Synchronize game audio separately.\nThe app does not modify OBS. Drag the output to move it; right-click to close.'],
'de':[
'Benutzer','Streamer','L – Zielverzögerung','Empfehlung: Messung ausstehend','Empfohlen: {ms} ms (p95 + 300)','Verarbeitung überschreitet die Zielverzögerung (+{ms} ms)',
'Ausgabefenster','OBS-Anleitung','Konfiguration kopieren','Spiel','Streamer-Ausgabegröße','Bereichsgrenzen',
'Ausgabe in OBS am umschließenden Rechteck der Bereiche ausrichten. Zwischenräume sind transparent; bei fehlendem Alpha pro Bereich zuschneiden.',
'1920×1080 bildet den Quell-Clientbereich proportional ab. In OBS am gesamten Spiel ausrichten. Transparenzunterstützung prüfen.',
'1. Fensteraufnahme: Spielfenster wählen.\n2. Spielquelle: Render Delay, insgesamt L = {latency} ms. Höchstens 500 ms je Filter: {chain}. Video Delay (Async) ist ein anderer Filter.\n3. Fensteraufnahme: {title}. Über dem Spiel platzieren, Größe und Position anpassen. Ausgabe nicht verzögern.\n4. Optional: Einstellungen → Erweitert → Streamverzögerung. Ersetzt die Quellverzögerung nicht. Spielaudio separat synchronisieren.\nOBS wird nicht verändert. Ausgabe ziehen; Rechtsklick schließt sie.'],
'fr':[
'Utilisateur','Streamer','L – latence cible','Recommandation : mesure en attente','Recommandé : {ms} ms (p95 + 300)','Le traitement dépasse la latence cible (+{ms} ms)',
'Fenêtre de sortie','Guide OBS','Copier la configuration','Jeu','Taille de sortie streamer','Limites des zones',
'Dans OBS, alignez la sortie sur le rectangle englobant les zones. Les espaces sont transparents ; recadrez par zone si la capture ne préserve pas l’alpha.',
'Le canevas 1920×1080 représente proportionnellement la zone cliente. Alignez-le sur tout le jeu dans OBS. Vérifiez la transparence.',
'1. Capture de fenêtre : choisissez le jeu.\n2. Filtres du jeu : Render Delay, total L = {latency} ms. Maximum 500 ms par filtre : {chain}. Video Delay (Async) est un autre filtre.\n3. Capture de fenêtre : {title}. Placez-la au-dessus du jeu et ajustez taille et position. Ne retardez pas cette sortie.\n4. Facultatif : Paramètres → Avancé → Délai du stream. Ne remplace pas le délai de la source. Synchronisez l’audio séparément.\nL’application ne modifie pas OBS. Faites glisser la sortie ; clic droit pour fermer.'],
'es':[
'Usuario','Streamer','L – latencia objetivo','Recomendación: esperando mediciones','Recomendado: {ms} ms (p95 + 300)','El procesamiento supera la latencia objetivo (+{ms} ms)',
'Ventana de salida','Guía OBS','Copiar configuración','Juego','Tamaño de salida','Límites de regiones',
'En OBS, alinea la salida con el rectángulo que engloba las regiones. Los huecos son transparentes; recorta por región si la captura no conserva alfa.',
'El lienzo 1920×1080 representa proporcionalmente el área cliente. Alinéalo con el juego completo en OBS. Comprueba la transparencia.',
'1. Captura de ventana: elige el juego.\n2. Filtros del juego: Render Delay, total L = {latency} ms. Máximo 500 ms por filtro: {chain}. Video Delay (Async) es otro filtro.\n3. Captura de ventana: {title}. Colócala encima del juego y ajusta tamaño y posición. No retrases esta salida.\n4. Opcional: Ajustes → Avanzado → Retraso del stream. No sustituye el retraso de la fuente. Sincroniza el audio aparte.\nLa aplicación no modifica OBS. Arrastra la salida; clic derecho para cerrar.'],
'pt':[
'Usuário','Streamer','L – latência alvo','Recomendação: aguardando medições','Recomendado: {ms} ms (p95 + 300)','O processamento excede a latência alvo (+{ms} ms)',
'Janela de saída','Guia OBS','Copiar configuração','Jogo','Tamanho da saída','Limites das regiões',
'No OBS, alinhe a saída ao retângulo que engloba as regiões. Os espaços são transparentes; recorte por região se a captura não preservar alfa.',
'A tela 1920×1080 representa proporcionalmente a área cliente. Alinhe-a ao jogo inteiro no OBS. Verifique a transparência.',
'1. Captura de janela: selecione o jogo.\n2. Filtros do jogo: Render Delay, total L = {latency} ms. Máximo 500 ms por filtro: {chain}. Video Delay (Async) é outro filtro.\n3. Captura de janela: {title}. Posicione acima do jogo e ajuste tamanho e posição. Não atrase esta saída.\n4. Opcional: Configurações → Avançado → Atraso da transmissão. Não substitui o atraso da fonte. Sincronize o áudio separadamente.\nO aplicativo não modifica o OBS. Arraste a saída; clique direito para fechar.'],
'ru':[
'Пользователь','Стример','L — целевая задержка','Рекомендация: ожидание измерений','Рекомендуется: {ms} мс (p95 + 300)','Обработка превышает заданную задержку (+{ms} мс)',
'Окно вывода','Инструкция OBS','Копировать настройки','Игра','Размер вывода','Границы областей',
'В OBS совместите вывод с общим прямоугольником областей. Промежутки прозрачны; обрежьте по областям, если захват не сохраняет альфа-канал.',
'Холст 1920×1080 пропорционально отображает клиентскую область. Совместите его со всей игрой в OBS. Проверьте прозрачность.',
'1. Захват окна: выберите игру.\n2. Фильтры игры: Render Delay, всего L = {latency} мс. Не более 500 мс на фильтр: {chain}. Video Delay (Async) — другой фильтр.\n3. Захват окна: {title}. Разместите над игрой, настройте размер и позицию. Не задерживайте этот вывод.\n4. Необязательно: Настройки → Расширенные → Задержка потока. Не заменяет задержку источника. Звук синхронизируйте отдельно.\nПрограмма не меняет OBS. Перетаскивайте вывод; правая кнопка закрывает его.'],
'zh':[
'用户','主播','L – 目标延迟','建议：等待测量','建议：{ms} 毫秒（p95 + 300）','处理时间超过目标延迟（+{ms} 毫秒）',
'输出窗口','OBS 指南','复制配置','游戏','主播输出尺寸','区域边界',
'在 OBS 中将输出对齐所选区域的包围矩形。区域之间透明；若采集不保留透明度，请按区域裁剪。',
'1920×1080 画布按比例映射源窗口客户区。在 OBS 中对齐整个游戏源，并检查透明度支持。',
'1. 窗口采集：选择游戏窗口。\n2. 游戏源滤镜：Render Delay，总计 L = {latency} 毫秒。每个滤镜最多 500 毫秒：{chain}。Video Delay (Async) 是另一种滤镜。\n3. 添加窗口采集：{title}。放在游戏源上方并调整尺寸、位置，不要延迟此输出。\n4. 可选：设置 → 高级 → 推流延迟。不能替代游戏源延迟。单独同步游戏音频。\n程序不会修改 OBS。拖动可移动输出，右键关闭。'],
'ja':[
'ユーザー','配信者','L – 目標遅延','推奨：計測待ち','推奨：{ms} ms（p95 + 300）','処理が目標遅延を超えています（+{ms} ms）',
'出力ウィンドウ','OBS ガイド','設定をコピー','ゲーム','配信出力サイズ','領域の外接矩形',
'OBS で出力を領域の外接矩形に合わせます。領域間は透明です。アルファを保持しない場合は領域ごとにクロップしてください。',
'1920×1080 キャンバスはソースのクライアント領域を比例表示します。OBS でゲーム全体に合わせ、透明度を確認してください。',
'1. ウィンドウキャプチャ：ゲームを選択。\n2. ゲームのフィルター：Render Delay、合計 L = {latency} ms。1 フィルター最大 500 ms：{chain}。Video Delay (Async) は別のフィルターです。\n3. ウィンドウキャプチャ：{title}。ゲームより上に配置し、サイズと位置を調整。この出力は遅延させません。\n4. 任意：設定 → 詳細設定 → 配信遅延。ソース遅延の代わりにはなりません。音声は別途同期します。\nOBS の設定は変更しません。ドラッグで移動、右クリックで閉じます。'],
'ar':[
'المستخدم','البث','L – التأخير المستهدف','التوصية: بانتظار القياس','الموصى به: {ms} مللي ثانية (p95 + 300)','تتجاوز المعالجة التأخير المستهدف (+{ms} مللي ثانية)',
'نافذة الإخراج','دليل OBS','نسخ الإعدادات','اللعبة','حجم إخراج البث','حدود المناطق',
'حاذِ الإخراج في OBS مع المستطيل المحيط بالمناطق. الفراغات شفافة؛ اقتصص كل منطقة إن لم يدعم الالتقاط قناة ألفا.',
'تعرض لوحة 1920×1080 مساحة نافذة المصدر بالتناسب. حاذها مع اللعبة بالكامل في OBS وتحقق من الشفافية.',
'1. التقاط نافذة: اختر اللعبة.\n2. مرشحات اللعبة: Render Delay بإجمالي L = {latency} مللي ثانية. الحد 500 لكل مرشح: {chain}. مرشح Video Delay (Async) مختلف.\n3. التقاط نافذة: {title}. ضعها فوق اللعبة واضبط الحجم والموقع. لا تؤخر هذا الإخراج.\n4. اختياري: الإعدادات ← متقدم ← تأخير البث. لا يستبدل تأخير المصدر. زامن صوت اللعبة منفصلاً.\nلا يغير البرنامج OBS. اسحب الإخراج لتحريكه؛ انقر بالزر الأيمن لإغلاقه.'],
'hi':[
'उपयोगकर्ता','स्ट्रीमर','L – लक्ष्य विलंब','सुझाव: माप की प्रतीक्षा','सुझाया गया: {ms} ms (p95 + 300)','प्रसंस्करण लक्ष्य विलंब से अधिक है (+{ms} ms)',
'आउटपुट विंडो','OBS सहायता','कॉन्फ़िगरेशन कॉपी करें','गेम','स्ट्रीमर आउटपुट आकार','क्षेत्रों की सीमाएँ',
'OBS में आउटपुट को चुने क्षेत्रों के बाहरी आयत से मिलाएँ। बीच की जगह पारदर्शी है; अल्फ़ा न मिलने पर हर क्षेत्र को अलग क्रॉप करें।',
'1920×1080 कैनवास स्रोत के क्लाइंट क्षेत्र को अनुपात में दिखाता है। OBS में पूरे गेम से मिलाएँ और पारदर्शिता जाँचें।',
'1. Window Capture: गेम चुनें।\n2. गेम फ़िल्टर: Render Delay, कुल L = {latency} ms। प्रति फ़िल्टर अधिकतम 500 ms: {chain}। Video Delay (Async) अलग फ़िल्टर है।\n3. Window Capture: {title}। गेम के ऊपर रखें और आकार व स्थिति मिलाएँ। इस आउटपुट को विलंब न दें।\n4. वैकल्पिक: Settings → Advanced → Stream Delay। यह स्रोत के विलंब का विकल्प नहीं है। गेम ऑडियो अलग समन्वित करें।\nऐप OBS नहीं बदलता। आउटपुट खींचकर ले जाएँ; दायाँ क्लिक बंद करता है।'],
}
for code,strings in values.items():
    assert len(strings)==len(keys),code
    file=root/(code+'.json'); data=json.loads(file.read_text(encoding='utf-8'))
    data.update({'stream.'+k:v for k,v in zip(keys,strings)})
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
