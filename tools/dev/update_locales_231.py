from pathlib import Path
import json
folder=Path(__file__).resolve().parents[2]/'dragonlens/locales'
texts={
'hu':['DeepL-kulcs mentve. Válaszd ki kézzel, vagy engedélyezd az automatikus használatot a Beállításokban.','Google (publikus)','HTTP-idő','Stabilitás-várakozás','Teljes idő'],
'en':['DeepL key saved. Select it manually, or allow automatic use in Settings.','Google (public)','HTTP time','Stability wait','Total time'],
'de':['DeepL-Schlüssel gespeichert. Manuell auswählen oder automatische Nutzung in den Einstellungen erlauben.','Google (öffentlich)','HTTP-Zeit','Stabilitätswartezeit','Gesamtzeit'],
'es':['Clave DeepL guardada. Selecciónalo manualmente o permite su uso automático en Ajustes.','Google (público)','Tiempo HTTP','Espera de estabilidad','Tiempo total'],
'fr':['Clé DeepL enregistrée. Sélectionnez-le manuellement ou autorisez son utilisation automatique dans les paramètres.','Google (public)','Durée HTTP','Attente de stabilité','Durée totale'],
'pt':['Chave DeepL salva. Selecione manualmente ou permita o uso automático nas Configurações.','Google (público)','Tempo HTTP','Espera de estabilidade','Tempo total'],
'ru':['Ключ DeepL сохранён. Выберите его вручную или разрешите автоматическое использование в настройках.','Google (публичный)','Время HTTP','Ожидание стабильности','Общее время'],
'zh':['DeepL 密钥已保存。请手动选择，或在设置中允许自动使用。','Google（公共）','HTTP 耗时','稳定性等待','总耗时'],
'ja':['DeepL キーを保存済みです。手動で選択するか、設定で自動使用を許可してください。','Google（公開）','HTTP 時間','安定化待機','合計時間'],
'ar':['تم حفظ مفتاح DeepL. اختره يدويًا أو اسمح بالاستخدام التلقائي في الإعدادات.','Google (عام)','زمن HTTP','انتظار الاستقرار','الوقت الكلي'],
'hi':['DeepL कुंजी सहेजी गई है। इसे स्वयं चुनें या सेटिंग में स्वचालित उपयोग की अनुमति दें।','Google (सार्वजनिक)','HTTP समय','स्थिरता की प्रतीक्षा','कुल समय'],
}
keys=['deepl_saved_hint','provider_google_public','stage_http','stage_stability','total_time']
for code,strings in texts.items():
    file=folder/(code+'.json'); data=json.loads(file.read_text(encoding='utf-8'))
    data.update(dict(zip(keys,strings))); file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
