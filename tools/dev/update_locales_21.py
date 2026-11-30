from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]
english={
 'platform_other':'Other','monitor':'Monitor','regions':'Subtitle regions','add':'Add','edit_region':'Edit','delete':'Delete',
 'style':'Style…','details':'Details','no_regions':'No region selected','running_regions':'Running – watching {count} regions',
 'region_number':'Region {number}','region_limit':'At most 3 regions per monitor. Delete a region to add another.',
 'monitor_missing':'disconnected','bold':'Bold','italic':'Italic','outline_on':'Outline','background_on':'Background',
 'overlay_mode':'Mode','mode_cover':'Cover','mode_beside':'Do not cover','save':'Save','cancel':'Cancel',
 'beside_hint':'Do not cover places subtitles outside every sampled region. Cover mode briefly hides overlays during sampling; this may be visible in recordings.',
 'translator_keys':'Translator keys','key_required':'Key required – Settings › Translator keys','key_stored':'Stored in Windows Credential Manager',
 'test':'Test','test_ok':'Connection test successful.','azure_region':'Azure resource region (if required)','llm_preset':'LLM preset','endpoint':'Endpoint URL','model':'Model',
 'invalid_endpoint':'Invalid endpoint or model. HTTPS required; HTTP allowed only for localhost. Never put a key into the URL.',
 'fallback':'Fallback translator','none':'None','badge_free':'FREE','badge_warning':'WARNING','badge_free_tier':'FREE ALLOWANCE','badge_paid':'PAID','badge_local':'LOCAL',
 'google_warning':'Google uses unofficial endpoints. Availability is not guaranteed; requests may be blocked. HTML and JSON endpoints belong to the same provider.',
 'google_warning_short':'Unofficial Google endpoint – availability is not guaranteed.',
 'google_unavailable':'The free Google endpoint is currently unavailable. Add a keyed translator, or change translator.',
 'error_prefix':'Error:','repeated':'repeated {count} times','fallback_active':'Switched to fallback translator: {provider}.',
 'reason_rate_limit':'too many requests','reason_forbidden':'forbidden','reason_unauthorized':'authentication failed','reason_provider_error':'provider error',
 'reason_http_error':'HTTP request failed','reason_timeout':'timeout','reason_network':'network error','reason_invalid_response':'invalid response',
 'reason_key_required':'key required','reason_unavailable':'temporarily unavailable',
 'capture_guard_failed':'Overlay-free capture could not be confirmed. Switched to Do not cover mode.',
 'capture_guard_slow':'Overlay hiding exceeded two frames. Switched to Do not cover mode to reduce flashing.',
 'no_overlay_space':'No free space outside the OCR regions for the overlay. Reduce or move the regions.',
 'repo_missing':'Developer update: no GitHub repository configured yet.','updates':'Updates (developer)','check_updates':'Check for updates',
 'update_available':'Update available: {version} – Update','updating':'Updating…','update_failed':'Update failed. See the log.',
 'update_success':'Update successful: {version}','update_failed_reason':'Update failed: {reason}',
 'data_folder':'Portable application data','path_note':'Settings, cache, logs and temporary files stay beside the executable.',
 'info_title':'DXGI monitor capture → OCR → translation → desktop overlay',
 'calibration_help':'Drag the region or its edges/corners. Enter saves; Esc cancels.',
}
hungarian={
 'platform_other':'Egyéb','monitor':'Monitor','regions':'Feliratterületek','add':'Hozzáadás','edit_region':'Szerkesztés','delete':'Törlés','style':'Stílus…','details':'Részletek',
 'no_regions':'Nincs kijelölt terület','running_regions':'Fut – {count} terület figyelése','region_number':'{number}. terület',
 'region_limit':'Monitoronként legfeljebb 3 terület adható meg. Új hozzáadásához törölj egy meglévőt.',
 'monitor_missing':'nincs csatlakoztatva','bold':'Félkövér','italic':'Dőlt','outline_on':'Körvonal','background_on':'Háttér',
 'overlay_mode':'Mód','mode_cover':'Takar','mode_beside':'Nem takar','save':'Mentés','cancel':'Mégse',
 'beside_hint':'A Nem takar mód minden mintázott területen kívülre helyezi a fordítást. Takar módban a mintavétel röviden elrejti az overlayt; ez a felvételen is látszhat.',
 'translator_keys':'Fordítókulcsok','key_required':'Kulcs szükséges – Beállítások › Fordítókulcsok','key_stored':'Mentve a Windows Hitelesítőadat-kezelőjében',
 'test':'Teszt','test_ok':'A kapcsolatteszt sikeres.','azure_region':'Azure-erőforrás régiója (ha szükséges)','llm_preset':'LLM-preset','endpoint':'Végpont URL','model':'Modell',
 'invalid_endpoint':'Hibás végpont vagy modell. HTTPS szükséges; HTTP csak localhost esetén használható. Kulcsot ne írj az URL-be.',
 'fallback':'Tartalék fordító','none':'Nincs','badge_free':'INGYENES','badge_warning':'FIGYELMEZTETÉS','badge_free_tier':'INGYENES KERET','badge_paid':'FIZETŐS','badge_local':'HELYI',
 'google_warning':'A Google nem hivatalos végpontokat használ. Működésük nem garantált, a kérések blokkolhatók. A HTML és JSON végpont ugyanahhoz a szolgáltatóhoz tartozik.',
 'google_warning_short':'Nem hivatalos Google-végpont – működése nem garantált.',
 'google_unavailable':'A Google ingyenes végpontja most nem elérhető. Adj meg kulcsos fordítót, vagy válts fordítót.',
 'error_prefix':'Hiba:','repeated':'ismétlődik, {count} alkalom','fallback_active':'Átváltva a tartalék fordítóra: {provider}.',
 'reason_rate_limit':'túl sok kérés','reason_forbidden':'tiltva','reason_unauthorized':'hibás hitelesítés','reason_provider_error':'szolgáltatói hiba',
 'reason_http_error':'HTTP-kérés sikertelen','reason_timeout':'időtúllépés','reason_network':'hálózati hiba','reason_invalid_response':'hibás válasz','reason_key_required':'kulcs szükséges','reason_unavailable':'átmenetileg nem elérhető',
 'capture_guard_failed':'Nem igazolható az overlay nélküli képkocka. A program Nem takar módra váltott.',
 'capture_guard_slow':'Az overlay rejtése túllépte a két képkockát. A villanás csökkentéséhez a program Nem takar módra váltott.',
 'no_overlay_space':'Nincs szabad hely az OCR-területeken kívül az overlaynek. Csökkentsd vagy mozgasd a régiókat.',
 'repo_missing':'Fejlesztői frissítés: még nincs GitHub-repó beállítva.','updates':'Frissítések (fejlesztői)','check_updates':'Frissítések keresése',
 'update_available':'Frissítés elérhető: {version} – Frissítés','updating':'Frissítés folyamatban…','update_failed':'A frissítés nem sikerült. Részletek a naplóban.','update_success':'Sikeres frissítés: {version}','update_failed_reason':'A frissítés nem sikerült: {reason}',
 'data_folder':'Hordozható alkalmazásadatok','path_note':'A beállítások, cache, naplók és ideiglenes fájlok az EXE mellett maradnak.',
 'info_title':'DXGI monitorrögzítés → OCR → fordítás → asztali overlay','calibration_help':'Húzd a régiót, az éleit vagy a sarkait. Enter: mentés, Esc: elvetés.',
}
keys='monitor regions add edit_region delete style details no_regions running_regions mode_cover mode_beside save cancel bold italic outline_on background_on translator_keys test badge_free badge_warning badge_free_tier badge_paid badge_local'.split()
rows={
 'de':['Monitor','Untertitelbereiche','Hinzufügen','Bearbeiten','Löschen','Stil…','Details','Kein Bereich ausgewählt','Aktiv – {count} Bereiche','Überdecken','Nicht überdecken','Speichern','Abbrechen','Fett','Kursiv','Kontur','Hintergrund','Übersetzerschlüssel','Test','KOSTENLOS','WARNUNG','FREIKONTINGENT','KOSTENPFLICHTIG','LOKAL'],
 'fr':['Écran','Zones de sous-titres','Ajouter','Modifier','Supprimer','Style…','Détails','Aucune zone sélectionnée','Actif – {count} zones','Recouvrir','Ne pas recouvrir','Enregistrer','Annuler','Gras','Italique','Contour','Arrière-plan','Clés de traduction','Tester','GRATUIT','AVERTISSEMENT','QUOTA GRATUIT','PAYANT','LOCAL'],
 'es':['Monitor','Áreas de subtítulos','Añadir','Editar','Eliminar','Estilo…','Detalles','Ningún área seleccionada','Activo – {count} áreas','Cubrir','No cubrir','Guardar','Cancelar','Negrita','Cursiva','Contorno','Fondo','Claves de traducción','Probar','GRATIS','AVISO','CUOTA GRATUITA','DE PAGO','LOCAL'],
 'pt':['Monitor','Áreas de legendas','Adicionar','Editar','Excluir','Estilo…','Detalhes','Nenhuma área selecionada','Ativo – {count} áreas','Cobrir','Não cobrir','Salvar','Cancelar','Negrito','Itálico','Contorno','Fundo','Chaves de tradução','Testar','GRÁTIS','AVISO','COTA GRÁTIS','PAGO','LOCAL'],
 'ru':['Монитор','Области субтитров','Добавить','Изменить','Удалить','Стиль…','Подробности','Область не выбрана','Работает – областей: {count}','Закрывать','Не закрывать','Сохранить','Отмена','Жирный','Курсив','Контур','Фон','Ключи переводчиков','Проверить','БЕСПЛАТНО','ВНИМАНИЕ','БЕСПЛАТНЫЙ ЛИМИТ','ПЛАТНО','ЛОКАЛЬНО'],
 'zh':['显示器','字幕区域','添加','编辑','删除','样式…','详情','未选择区域','运行中 – {count} 个区域','覆盖','不覆盖','保存','取消','粗体','斜体','描边','背景','翻译密钥','测试','免费','警告','免费额度','付费','本地'],
 'ja':['モニター','字幕領域','追加','編集','削除','スタイル…','詳細','領域が選択されていません','実行中 – {count} 領域','覆う','覆わない','保存','キャンセル','太字','斜体','縁取り','背景','翻訳キー','テスト','無料','警告','無料枠','有料','ローカル'],
 'ar':['الشاشة','مناطق الترجمة','إضافة','تحرير','حذف','النمط…','التفاصيل','لم يتم تحديد منطقة','قيد التشغيل – {count} مناطق','تغطية','بدون تغطية','حفظ','إلغاء','عريض','مائل','الحدود','الخلفية','مفاتيح المترجم','اختبار','مجاني','تحذير','حصة مجانية','مدفوع','محلي'],
 'hi':['मॉनिटर','उपशीर्षक क्षेत्र','जोड़ें','संपादित करें','हटाएँ','शैली…','विवरण','कोई क्षेत्र नहीं चुना गया','चालू – {count} क्षेत्र','ढकें','न ढकें','सहेजें','रद्द करें','मोटा','तिरछा','रूपरेखा','पृष्ठभूमि','अनुवाद कुंजियाँ','परीक्षण','मुफ़्त','चेतावनी','मुफ़्त सीमा','सशुल्क','स्थानीय'],
}
for path in (root/'dragonlens/locales').glob('*.json'):
    values=json.loads(path.read_text(encoding='utf-8')); values.update(english)
    if path.stem=='hu': values.update(hungarian)
    if path.stem in rows:
        assert len(keys)==len(rows[path.stem]); values.update(dict(zip(keys,rows[path.stem])))
    path.write_text(json.dumps(values,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
