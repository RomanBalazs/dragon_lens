# Google-transzport – DragonLens 2.2.1

2026. november 25. A megvalósítás DragonLensben írt, saját kód.

A [LunaTranslator Google-modulját](https://github.com/HIllya51/LunaTranslator/blob/main/src/LunaTranslator/translator/google.py)
kizárólag a viselkedés tanulmányozásához néztük meg. A projekt GPL-3.0 licencű;
sem forráskódja, sem konstansai, sem felületi szövegei nem kerültek át. Nincs
LunaTranslator-függőség, böngészős vezérlés vagy átvett klienskulcs.

A kiválasztott URL a DragonLens korábbi JSON-transzportjában már szerepelt:
`https://translate.googleapis.com/translate_a/single`. Az önálló próbában a
`client=gtx`, `sl=en`, `tl=hu`, `dt=t`, `q=<saját tesztmondat>` GET-paramétereket
ellenőriztük, 3 s kapcsolati és 5 s olvasási timeouttal. Ez nem dokumentált,
nem hivatalos Google API. A mostani élő válasz **HTTP 429, text/html** volt,
ezért ezen a hálózaton a sikeres válasz feldolgozása nem igazolt. A korábbi
DragonLens-próba JSON-válaszát és a fragmentum-feldolgozást regressziós mockok
ellenőrzik; nem állítjuk, hogy a publikus végpont mindig működik.

Külön kutatási kérés ugyanilyen formátummal a `translate.google.com` gazdagépre
is HTTP 429-et adott. Ez nem került a runtime tartalékai közé; a program továbbra
is egyetlen konfigurált végpontot használ. Biztonsági ellenőrzés megkerülése,
böngésző-automatizálás vagy klienskulcs átvétele nem történt.

A `google_public_endpoint` HTTPS URL módosítható a Beállításokban. Nem enged
URL-be ágyazott hitelesítést, queryt vagy fragmentet. Egyetlen végpont aktív,
redirect követése tiltott; nincs automatikus HTML/JSON-végpontváltás.

Saját ütemező: egy worker, egy persistent Session, legfeljebb egy kérés,
legalább 1 s kezdési időköz. A legfeljebb 4000 karakteres kérések azonos
nyelvpárú, rövid gyűjtési ablakban érkezett feliratokat egy véletlen jelölővel
összefűzhetik. A jelölők és a nem üres válaszok száma ellenőrzött; eltéréskor
külön, ugyancsak ütemezett kérések következnek. Nem használunk külső tokenkódot.

403/429 után 60/300/900 s cooldown van; az elutasított helyi várakozás nem
hálózati kérés és nem új hibaszámláló-esemény. A generáció-ellenőrzés küldés
előtt, várakozás után és eredményátadás előtt is fut.

A kulcsos út változatlanul a [Google Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate),
Credential Managerből olvasott kulccsal, hitelesítési fejlécben. Éles Cloud-kulcs
nem áll rendelkezésre, ezért ezt a protokollt mockolt teszt ellenőrzi.

A 65 másodperces, valódi WGC + Windows OCR + hálózati próba saját natív
tesztablakot használt, nem böngészőt vagy felhasználói tartalmat. Eredménye:
`.tools/native-verification/2.2.1/google-live.json`; a Részletek nézet képe:
`google-live-details.png`. Két 429, 0 sikeres fordítás; a program futva maradt,
a 60 s, majd 300 s visszaszámlálás és a kulcsot kérő üzenet megjelent.
