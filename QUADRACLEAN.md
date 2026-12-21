# QuadraClean 1.0 · Pulire un modello importato

[Scarica QuadraClean per Blender](https://raw.githubusercontent.com/os3albert/QuadraFit/quadraclean-v1.0.0/downloads/quadraclean-1.0.0/quadraclean-1.0.0.zip) · [Test](TESTS.md#quadraclean) · [Guida a QuadraFit e QuadraZone](GUIDA.md)

Estensione autonoma per Blender 4.3 o successivo. Funziona in locale con il Python incluso in Blender. Puoi usarla anche senza QuadraFit e QuadraZone.

**Installazione** — In Blender apri **Edit → Preferences → Get Extensions**, apri il menu in alto a destra e scegli **Install from Disk**. Seleziona lo ZIP ancora compresso e abilita QuadraClean. Se Safari lo scompatta, disattiva l’apertura automatica dei file scaricati e scaricalo di nuovo.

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
