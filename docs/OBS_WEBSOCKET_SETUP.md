# OBS WebSocket beállítás / OBS WebSocket setup

Ez a dokumentum két nyelven készült. Előbb a magyar, utána az angol változat következik.
This document is available in two languages. The Hungarian version comes first, followed by the English version.

---

# MAGYAR

## 1. Mi ez, és miért kell

Az OBS WebSocket egy helyi kapcsolat az OBS és a DragonLens között. A DragonLens ezen
keresztül hozza létre a jeleneteket a "Stream / Recording ready setup" funkcióban.
A kapcsolat csak a saját gépeden (`localhost`) érhető el, az internetről nem.

Az OBS WebSocket alapból ki van kapcsolva, ezt egyszer be kell kapcsolni.

## 2. WebSocket bekapcsolása az OBS-ben

1. Indítsd el az OBS Studio-t.
2. Menüsor: **Eszközök** (Tools) → **WebSocket-szerver beállításai** (WebSocket Server Settings).
3. Jelöld be az **Enable WebSocket server** (WebSocket-szerver engedélyezése) négyzetet.
4. Ellenőrizd a portot: a **Server Port** legyen **4455**. Ha más portot állítottál be,
   a DragonLens nem találja meg az OBS-t.
5. Jelöld be az **Enable Authentication** (Hitelesítés engedélyezése) négyzetet.
6. Adj meg egy jelszót a **Server Password** (Szerver jelszó) mezőben. Ezt a jelszót a
   DragonLens később kéri.
7. Kattints az **OK** gombra.

Ha a menüfelirat az OBS-verziódban kicsit más, keresd a **WebSocket Server Settings**
(WebSocket-szerver beállításai) részt. A lényeg a két négyzet és a jelszó.

## 3. A jelszó megtalálása

A jelszót te adod meg az OBS-ben a 6. lépésnél. Ha elfelejtetted:

1. **Eszközök → WebSocket-szerver beállításai**.
2. Kattints a **Show Connect Info** (Kapcsolódási információ megjelenítése) gombra.
3. Megjelenik a szerver címe és a jelszó. Innen tudod kimásolni.

A jelszó megváltoztatásához írj új értéket a **Server Password** mezőbe, majd kattints az
**OK** gombra. Az új jelszót a DragonLens-ben is meg kell adni.

## 4. Jelszó megadása a DragonLens-ben

1. A DragonLens-ben válaszd a **Streamer** tabot.
2. Kattints a **Stream / Recording ready setup** gombra.
3. Ha még nincs mentett jelszó, megjelenik a jelszó-kérő ablak. Írd be az OBS-ben
   beállított jelszót.
4. Ha szeretnéd, hogy a program megjegyezze, jelöld be a **Jelszó mentése** (Save password)
   négyzetet. Ekkor a jelszó a Windows Hitelesítő adatok kezelőjébe kerül.
5. Ha a jelszó helyes, a program ellenőrzi az OBS állapotát, és megjeleníti a tervet.

## 5. Hol tárolja a DragonLens a jelszót

- Windows **Hitelesítő adatok kezelője** (Credential Manager)
- Bejegyzés neve: `Dragon989.DragonLens.OBS`
- A jelszó nem kerül a beállítófájlba, a naplóba vagy a vágólapra.

Mentett jelszó törlése:
1. Windows keresés: **Hitelesítő adatok kezelője**.
2. **Windows-hitelesítő adatok** fül.
3. Keresd meg a `Dragon989.DragonLens.OBS` bejegyzést, majd válaszd az **Eltávolítás** lehetőséget.

## 6. Gyakori hibák

| Üzenet | Jelentés | Teendő |
|---|---|---|
| "Az OBS Studio nem fut" | Az OBS nincs elindítva | Indítsd el az OBS-t, majd az Újrapróbálás gomb |
| "Az OBS WebSocket nem érhető el" | A szerver ki van kapcsolva, vagy más a port | Ellenőrizd az Enable WebSocket server négyzetet és a 4455-ös portot |
| "Kapcsolat / hitelesítés sikertelen" | A jelszó nem egyezik | Írd be újra az OBS Show Connect Info részében látható jelszót |
| A jelszó-kérő újra megjelenik | A mentett jelszó régi | Add meg az aktuális jelszót, és jelöld be a mentést |

## 7. Biztonsági tudnivalók

- A WebSocket-jelszót ne oszd meg másokkal.
- Ha nem használod a funkciót, vedd ki a pipát az Enable WebSocket server négyzetből.
- A DragonLens nem olvas és nem ír stream-kulcsot, streamszolgáltatót, kódolási
  beállítást, bitrátát vagy felvételi mappát.

---

# ENGLISH

## 1. What it is and why it is needed

The OBS WebSocket is a local connection between OBS and DragonLens. DragonLens uses it to
create the scenes in the "Stream / Recording ready setup" feature. The connection is
reachable only on your own computer (`localhost`), not from the internet.

The OBS WebSocket is disabled by default. Enable it once.

## 2. Enable the WebSocket server in OBS

1. Start OBS Studio.
2. Menu bar: **Tools** → **WebSocket Server Settings**.
3. Tick **Enable WebSocket server**.
4. Check the port: **Server Port** must be **4455**. If you changed it, DragonLens
   cannot find OBS.
5. Tick **Enable Authentication**.
6. Enter a password in **Server Password**. DragonLens will ask for it later.
7. Click **OK**.

If the menu text is slightly different in your OBS version, look for
**WebSocket Server Settings**. The important parts are the two checkboxes and the password.

## 3. Find the password

You set the password yourself in step 6. If you forgot it:

1. **Tools → WebSocket Server Settings**.
2. Click **Show Connect Info**.
3. The server address and password are shown. Copy the password from there.

To change it, enter a new value in **Server Password** and click **OK**. The new password
must then also be entered in DragonLens.

## 4. Enter the password in DragonLens

1. In DragonLens, select the **Streamer** tab.
2. Click **Stream / Recording ready setup**.
3. If no password is stored yet, a password prompt appears. Enter the password set in OBS.
4. To keep it, tick **Save password**. It is then stored in Windows Credential Manager.
5. If the password is correct, DragonLens checks the OBS state and shows the setup plan.

## 5. Where DragonLens stores the password

- Windows **Credential Manager**
- Entry name: `Dragon989.DragonLens.OBS`
- The password is never written to the settings file, the log, or the clipboard.

To remove a stored password:
1. Windows search: **Credential Manager**.
2. Open the **Windows Credentials** tab.
3. Find `Dragon989.DragonLens.OBS` and choose **Remove**.

## 6. Common errors

| Message | Meaning | What to do |
|---|---|---|
| "OBS Studio is not running" | OBS is not started | Start OBS, then click Retry |
| "OBS WebSocket is not reachable" | Server disabled, or different port | Check Enable WebSocket server and port 4455 |
| "Connection/authentication failed" | Password does not match | Enter the password shown in OBS Show Connect Info |
| Password prompt appears again | Stored password is outdated | Enter the current password and tick Save password |

## 7. Security notes

- Do not share the WebSocket password.
- If you do not use the feature, untick **Enable WebSocket server** in OBS.
- DragonLens does not read or write the stream key, streaming service, encoder settings,
  bitrate, or recording folder.
