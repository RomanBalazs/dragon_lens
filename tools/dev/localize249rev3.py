"""Author the three revision3 presentation strings in all supported locales."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
values={
'hu':('Figyelem – aktív ablak szükséges','Új feliratterület hozzáadásához vagy egy meglévő terület szerkesztéséhez a kiválasztott ablaknak előtérben kell lennie.','{action}: a forrásablak most nincs előtérben. Hozd előtérbe a pontos kijelöléshez; a Ctrl+Alt+E is használható.'),
'en':('Warning – active window required','To add a new subtitle region or edit an existing one, the selected source window must be in the foreground.','{action}: the source window is not in the foreground. Bring it forward for accurate selection; Ctrl+Alt+E is also available.'),
'de':('Achtung – aktives Fenster erforderlich','Um einen neuen Untertitelbereich hinzuzufügen oder einen vorhandenen zu bearbeiten, muss das ausgewählte Quellfenster im Vordergrund sein.','{action}: Das Quellfenster ist nicht im Vordergrund. Hole es für eine genaue Auswahl nach vorn; auch Ctrl+Alt+E ist verfügbar.'),
'fr':('Attention – fenêtre active requise','Pour ajouter une zone de sous-titres ou modifier une zone existante, la fenêtre source sélectionnée doit être au premier plan.','{action} : la fenêtre source n’est pas au premier plan. Placez-la devant pour une sélection précise ; Ctrl+Alt+E est également disponible.'),
'es':('Atención: se requiere una ventana activa','Para añadir una región de subtítulos o editar una existente, la ventana de origen seleccionada debe estar en primer plano.','{action}: la ventana de origen no está en primer plano. Tráela al frente para seleccionar con precisión; también puedes usar Ctrl+Alt+E.'),
'pt':('Atenção – janela ativa necessária','Para adicionar uma região de legendas ou editar uma existente, a janela de origem selecionada deve estar em primeiro plano.','{action}: a janela de origem não está em primeiro plano. Traga-a para a frente para uma seleção precisa; Ctrl+Alt+E também está disponível.'),
'ru':('Внимание — требуется активное окно','Для добавления области субтитров или изменения существующей выбранное окно источника должно находиться на переднем плане.','{action}: окно источника сейчас не на переднем плане. Переведите его вперёд для точного выделения; также доступно Ctrl+Alt+E.'),
'zh':('警告：需要活动窗口','添加新的字幕区域或编辑现有区域时，所选源窗口必须位于前台。','{action}：源窗口当前不在前台。请将其置于前台以准确选择；也可使用 Ctrl+Alt+E。'),
'ja':('注意：アクティブなウィンドウが必要です','新しい字幕領域を追加したり既存の領域を編集したりするには、選択したソースウィンドウを前面に表示してください。','{action}：ソースウィンドウが前面にありません。正確に選択するため前面に表示してください。Ctrl+Alt+E も使用できます。'),
'ar':('تنبيه – يلزم تنشيط النافذة','لإضافة منطقة ترجمة جديدة أو تعديل منطقة موجودة، يجب أن تكون نافذة المصدر المحددة في المقدمة.','{action}: نافذة المصدر ليست في المقدمة حاليًا. أحضرها إلى المقدمة للتحديد بدقة؛ يمكنك أيضًا استخدام Ctrl+Alt+E.'),
'hi':('चेतावनी – सक्रिय विंडो आवश्यक है','नया उपशीर्षक क्षेत्र जोड़ने या मौजूदा क्षेत्र संपादित करने के लिए चुनी हुई स्रोत विंडो सामने होनी चाहिए।','{action}: स्रोत विंडो अभी सामने नहीं है। सटीक चयन के लिए इसे सामने लाएँ; Ctrl+Alt+E भी उपलब्ध है।'),
}
for code,strings in values.items():
    path=ROOT/'dragonlens/locales'/f'{code}.json';data=json.loads(path.read_text(encoding='utf-8'))
    data.update(dict(zip(('workspace.foreground_title','workspace.foreground_body','workspace.foreground_attempt'),strings)))
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
