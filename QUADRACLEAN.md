# QuadraClean 1.3.2 · Pulire un modello importato

[Scarica QuadraClean per Blender](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadraclean-1.3.2.zip) · [Test](TESTS.md#quadraclean) · [Guida a QuadraFit e QuadraZone](GUIDA.md)

Estensione autonoma per Blender 4.3 o successivo. Funziona in locale con il Python incluso in Blender. Puoi usarla anche senza QuadraFit e QuadraZone.

**Installazione** — In Blender apri **Edit → Preferences → Get Extensions**, apri il menu in alto a destra e scegli **Install from Disk**. Seleziona lo ZIP ancora compresso e abilita QuadraClean. Se Safari lo scompatta, disattiva l’apertura automatica dei file scaricati e scaricalo di nuovo.

## Ripristinare il colore dopo il remesh

La funzione è inclusa in QuadraClean 1.3.2 ed è disponibile anche come [QuadraTexture 1.2.2 autonomo](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadratexture-1.2.2.zip). Basta installare uno dei due ZIP. In entrambi i casi usa **Object Mode** e apri il relativo pannello con **N**.

**Se hai ancora l’originale e devi fare il Voxel Remesh**

1. Seleziona l’originale con texture integra. Scegli 1024 px per una prova o 2048 px per i dettagli.
2. Imposta **Voxel sul lato lungo**. Inizia da 224. Un valore maggiore riduce la dimensione delle celle e richiede più tempo e memoria. Il comando usa l’oggetto attivo come sorgente.
3. Premi **Voxel + texture su copia**. Aspetta il completamento. Il calcolo locale può impegnare l’interfaccia. Controlla il risultato in Material Preview.

**Se hai già fatto il remesh e vedi linee sulla texture**

1. Conserva la mesh dopo il remesh. Se hai sovrascritto la sorgente, reimporta il GLB originale nello stesso punto, con scala e posa corrispondenti. Puoi nasconderlo con l’occhio dell’Outliner.
2. Seleziona la mesh da correggere e nel campo **Originale** scegli la mesh importata con le UV integre. Sul risultato di QuadraFit puoi lasciare vuoto il campo per risalire alla sorgente. In caso di superfici sovrapposte preferisci la parte isolata con UV integre.
3. Premi **Ripristina texture**. Viene creata una nuova copia statica della forma valutata, con un nuovo atlante UV e una nuova immagine del colore incorporata. In QuadraClean usa **Esporta copia GLB**. Con QuadraTexture usa l’esportatore glTF di Blender con **Selected Objects**. Nel render resta abilitata la sorgente.
4. Verifica le zone vicine fra loro, soprattutto denti, labbra, palpebre, dita e tessuti a contatto. Campioni lontani indica quanti pixel sono stati proiettati a più del 3% della diagonale della sorgente. Anche una distanza piccola può corrispondere allo strato sbagliato.

**Se al bordo compare il colore del lato opposto** apri lo Shader Editor sulla sorgente e controlla **Image Texture → Extension**. Se l’immagine deve finire al bordo, scegli **Extend** e ripeti il trasferimento partendo dalla sorgente integra. Se il motivo si ripete intenzionalmente, lascia **Repeat**. **Mirror** riflette il motivo e **Clip** usa nero fuori immagine nel trasferimento opaco. Ogni nodo conserva la propria modalità. **Closest** legge il pixel più vicino, **Linear** interpola i quattro vicini. Per **Cubic** e **Smart** si usa un’approssimazione bilineare.

**Quale materiale viene letto.** Il trasferimento parte dall’ingresso Surface del nodo Material Output attivo per il motore di render. Segue i nodi Reroute fra lo shader e l’uscita, fra UV e Vector e fra Color e Base Color. Collega l’uscita Color di Image Texture al Principled BSDF. Alpha, percorsi interrotti e collegamenti silenziati non forniscono il colore richiesto. Un vecchio Principled scollegato viene ignorato. Mix Shader e gruppi sul percorso della superficie richiedono di preparare prima una copia semplificata del materiale.

**Più mappe UV.** Se l’ingresso Vector è libero o usa Texture Coordinate → UV, il campionatore legge la mappa attiva per il render. Un nodo UV Map con nome esplicito ha precedenza per quel materiale. Puoi lasciare aperta un’altra mappa nell’editor. Se manca il nome indicato, correggilo sulla sorgente. Le coordinate dell’istanza e i nodi di trasformazione restano esclusi.

![Prova sintetica con una mappa rossa per l’editor e una verde per il render](docs/profilo-uv.png)

**Limiti** — Il trasferimento riguarda il colore di base opaco da una Image Texture collegata direttamente o tramite Reroute a Base Color di Principled BSDF con UV dirette. Il modello risultante ha un singolo materiale. Normal map, rugosità, metallo, trasparenze, nodi procedurali, UDIM, pesi e rig richiedono un passaggio dedicato. Le texture mancanti o già danneggiate sulla sorgente richiedono una copia integra. Una texture recuperata non ricostruisce le parti geometriche perse col Voxel Remesh. Per animare, finalizza prima la retopologia e poi prepara i materiali sul risultato.

## Quali linee vedi?

Seleziona la mesh, porta il mouse nella vista 3D e premi **N → QuadraClean → Vista pulita**. Per confrontare, premi **Ripristina vista** nella stessa vista 3D, prima di chiudere il file.

| Cosa osservi | Come procedere |
| --- | --- |
| Sparisce il reticolo nero o arancione | Era il wireframe di Blender. Puoi fermarti qui. Il reticolo della vista 3D è escluso dal GLB. |
| Rimangono sottili stacchi di luce sulla pelle o sul tessuto | In Object Mode prova **Analizza bordi** e poi **Salda e leviga**. |
| Con il reticolo attivo vedi fasce di triangoli molto ravvicinati | Scegli **Salda e uniforma densità** sulla sorgente. Controlla il risultato anche con **Ripristina vista**. |
| Le linee appaiono solo con il materiale o la normal map | Controlla le immagini e le UV con lo Shader Editor. La pulizia conserva le immagini e può richiedere un nuovo bake per le normali. |
| Vedi veri tubi o listelli in rilievo | Controlla il modificatore Wireframe. Disattivalo prima di creare la copia. Per geometria già convertita in mesh serve un intervento sulla forma. |

**Vista pulita** spegne il reticolo della vista e la visualizzazione degli spigoli dell’oggetto attivo. In Edit Mode spegne temporaneamente tutte le sovrapposizioni, compresi i segni di selezione. In modalità Wireframe passa a Solid. Le impostazioni della vista possono essere salvate nel file, la memoria del pulsante di ripristino dura fino al cambio del file o alla disattivazione dell’estensione.

## Una copia su cui lavorare

**Non saldare cuciture** è attivo per impostazione predefinita. In **Analizza bordi** e nella copia protegge una coppia di orli coincidenti se almeno uno è marcato con **Ctrl+E → Mark Seam**. Su un’importazione GLB i tagli delle UV potrebbero essere privi di questo segno. Controllali prima di saldare. Disattiva la protezione solo per riunire bordi marcati di proposito, poi ripeti **Analizza bordi**. Restano attivi gli altri filtri di compatibilità.

1. In **Object Mode** scegli la mesh nell’Outliner. Se il modello contiene vari oggetti, lavora su uno alla volta. La copia statica incorpora la posa e i modificatori visibili. Rig, shape key e animazioni rimangono sulla sorgente.
2. Lascia **Rispetta materiali** attivo e **Proteggi pieghe da (°)** a 55. Premi **Analizza bordi**. Le isole sono gruppi di geometria connessa, anche sullo stesso oggetto. Il conteggio a destra stima quante resteranno. Ripeti l’analisi dopo ogni modifica.
3. Scegli **una** delle due operazioni. Entrambe nascondono la sorgente nella vista 3D e selezionano la copia. Per provarle entrambe, usa prima **Torna all’originale**.
   - **Salda e leviga** riunisce coppie compatibili di bordi esattamente sovrapposti e orientati in senso opposto. Mantiene le posizioni. Rimuove le normali personalizzate sulla copia e ricalcola l’ombreggiatura liscia rispettando gli spigoli netti.
   - **Salda e uniforma densità** esegue anche una redistribuzione locale. Inizia con **5 passi**. Per dettagli delicati prova 1–2. I punti scorrono lungo la superficie con uno spostamento limitato. Restano fermi bordi aperti, spigoli protetti e cuciture contrassegnate ancora presenti. Una disuniformità minore indica spigoli di lunghezza più simile attorno ai vertici.
4. Ispeziona occhi, labbra, zip, cuciture e strati sovrapposti. Per proteggere più pieghe, torna alla sorgente e abbassa l’angolo. Due parti volute con bordi perfettamente coincidenti e materiali uguali possono sembrare una cucitura da unire. In caso di dubbio usa solo la vista pulita.
5. Salva il **.blend** per proseguire con la superficie saldata. Nell’Outliner l’occhio governa la visibilità e la fotocamera governa il render. Di base il render usa la sorgente. Per renderizzare la copia spegni la fotocamera sulla sorgente e accendila solo sulla copia scelta.
6. Con la copia attiva premi **Esporta copia GLB** e scegli un nuovo nome. L’esportazione usa l’esportatore glTF incluso in Blender e include solo quella copia. Materiali procedurali complessi possono richiedere il bake.

## Cosa preserva

Il numero di facce, gli indici dei materiali e le coordinate UV per angolo vengono controllati durante la copia. Le immagini e i materiali sono condivisi con la sorgente. Duplicali prima di dipingerci sopra. Spostare i vertici può deformare il disegno anche con UV identiche. Per mantenere esattamente la posizione di ogni punto scegli **Salda e leviga**.

Il formato GLB può memorizzare più vertici per lo stesso punto dove cambiano UV o normali. Al rientro in Blender il conteggio può quindi aumentare. Verifica l’aspetto in modalità materiale e conserva il .blend come copia di lavoro.

La redistribuzione attenua le differenze locali. La quantità di triangoli resta invariata. Per ridurre il numero di facce o costruire una nuova topologia a quad passa a [QuadraFit](GUIDA.md). Se vuoi usare le discontinuità come confini di selezione con QuadraZone, parti dall’originale prima di uniformare.
