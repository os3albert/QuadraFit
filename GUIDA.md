# QuadraFit 0.19 · Guida pratica

[Scarica lo ZIP per Blender](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadrafit-0.19.0.zip) · [Scene di esempio](downloads/0.3.0) · [Misure e test](TESTS.md)

Per isolare un capo vai a [QuadraZone](#selezionare-abiti-e-superfici-con-quadrazone). Per correggere una zona da una foto vai a [Ricostruire una parte da una foto](#ricostruire-una-parte-da-una-foto). Per un personaggio da animare vai a [Bipede FK](#animare-un-personaggio-con-bipede-fk). Per le altre forme segui i passaggi qui sotto.

Per nascondere le linee del reticolo, saldare le divisioni di un GLB o rendere più regolare la spaziatura dei punti usa [QuadraClean, estensione separata](QUADRACLEAN.md).

## Raccordi del viso

1. Scegli **Character**, attiva la simmetria X e **Anelli occhi e bocca**. Lascia **Rilassamento** almeno a 4. La rifinitura automatica richiede anelli validi e si disattiva in presenza di guide attive o di protezione degli spigoli netti.
2. Premi **Retopologia completa**. Con **Patch e flussi** segui le file attorno alle palpebre e agli angoli della bocca. Controlla gli spigoli anche in Edit Mode, specialmente nel punto in cui finisce un anello. Il colore indica una regione e può cambiare dopo la rifinitura.
3. Torna alla mesh di risultato, crea le [pose del viso](#pose-del-viso) e prova i cursori a 0,5 e 1. Controlla la palpebra di profilo e il sorriso a tre quarti. Una svolta che rimane accanto a un polo può richiedere una modifica manuale dei collegamenti.

![Tre esempi sintetici con reticolo, pannello e nodi](docs/raccordi.png)

La griglia a sinistra rende visibile lo spostamento degli spigoli. La misura riassume le due direzioni della fascia centrale. Sul modello il motore può lasciare intatta la griglia se il nuovo passo peggiora l’aderenza locale, il flusso o rende invalida una posa.

In **QuadraZone** puoi cliccare anche dentro un pannello che supera ovunque la soglia di densità. Nel test il quadratino arancione indica il clic. Il materiale diverso delimita le 36 facce con la protezione materiali attiva. Una semplice cresta densa sulla stessa superficie continua a separare le regioni.

In **QuadraClean** e **QuadraTexture** puoi mantenere i pallini Reroute lungo le connessioni UV e colore. Verifica che sia collegata l’uscita **Color** della texture. [Limiti del recupero](QUADRACLEAN.md).

## Pose del viso

![Manichino sintetico con le pose calcolate dalla mesh finita](docs/pose-viso.png)

1. Parti da un personaggio neutro con Z verso l’alto e viso rivolto verso −Y locale. Usa **Character**, simmetria X e **Anelli occhi e bocca**. Esegui **Retopologia completa** e verifica gli anelli in **Patch e flussi**. Esci dalla visualizzazione prima di proseguire.
2. Seleziona il risultato in **Object Mode**. Sotto **Patch e flussi** premi **Crea pose del viso**. Servono le etichette degli anelli, una mesh locale indipendente e nessuna chiave di forma preesistente. Le griglie precedenti con le stesse etichette sono utilizzabili. Il comando non appare sul solo rig Bipede FK.
3. Apri **Pose del viso**. Porta una palpebra a 0,5, poi a 1. Prova la seconda e aggiungi il sorriso. +X e −X sono i lati locali del modello. Per la posa neutra riporta tutti i valori a zero. Puoi animare i cursori come le altre chiavi di forma di Blender.
4. In vista frontale e a tre quarti controlla la distanza dal bulbo e gli angoli delle labbra. Le palpebre si abbassano solo in parte. Queste tre pose iniziali richiedono una verifica sul tuo rig, specialmente con una mandibola mobile o modificatori. I controlli riguardano la mesh di base e valori da 0 a 1.

Se il controllo rileva contatti, pieghe o spigoli troppo deformati, l’operazione si interrompe prima di aggiungere le chiavi. Verifica che le fasce siano ancora integre. Se hai già chiavi di forma, lavora su una copia indipendente e conserva intatta la versione animata.

**Pieghe e selezioni.** La soglia di **Piega minima** si applica anche a **H**, a **Seleziona buchi interni** e al recupero automatico durante l’estrazione. Per aggiungere una faccia separata da una piega selezionala manualmente oppure porta la soglia a 180° per disattivare il filtro. Questa opzione riguarda la selezione di facce esistenti. Controlla separatamente le impostazioni di chiusura geometrica di QuadraFit.

## Profilo, pieghe e colore

![Nei test sintetici resta il 23% dell’errore del rilievo, la selezione si ferma a 10 facce e il colore segue la UV del render](docs/profilo-uv.png)

- **Viso.** Imposta Character, simmetria X e anelli occhi e bocca su un personaggio frontale in posa neutra. Avvia la retopologia completa. Quando il motore automatico ha ricostruito un volume chiuso e ha accettato anelli e recupero dettagli, prova a rifinire il naso senza spostare palpebre e labbra. Controlla il profilo in vista laterale e a tre quarti. In **Patch e flussi** segui gli spigoli e verifica che i raccordi restino regolari durante un sorriso. I colori delimitano regioni. La rifinitura conserva la connettività e non aggiunge anelli a Bipede FK.
- **Giacca.** Posiziona il cursore sul pannello principale. Per la piega a 90° della figura imposta **Piega minima** a 35° e **Chiudi interruzioni** a 3. Il risvolto stretto resta selezionabile a parte. Se vuoi includerlo, attiva **Mantieni selezione** e clicca sul risvolto. Con 180° il filtro angolare è disattivato.
- **Colore.** Se l’editor mostra una mappa di lavoro, controlla la mappa contrassegnata dalla fotocamera o il nodo UV Map del materiale originale. Il recupero del colore usa quella scelta anche quando due materiali condividono la stessa immagine. [Preparare la sorgente](QUADRACLEAN.md).

La figura riassume tre prove sintetiche. Il 23% indica il residuo rispetto alla griglia piana iniziale del test, senza previsioni sul risultato di un volto reale.

## Flusso adattivo

1. Seleziona la scultura in **Object Mode**. Apri **N → QuadraFit → Character**. Scegli il profilo prima della simmetria perché il profilo ripristina la modalità asimmetrica.
2. Imposta il numero di quad. Scegli **Simmetria → X** e **Centro mesh** per un personaggio centrato fra i due estremi. Per una giacca con una sola tasca lascia **Asimmetrica**.
3. Premi **Retopologia completa**. Gli anelli di una mesh già a quad, entro il 5% del budget, sono la prima griglia candidata. Se la qualità è insufficiente il calcolo può ricostruirli. Su una scultura triangolata la griglia viene generata da zero.
4. Ispeziona **Patch e flussi**. Il pannello riporta la deviazione media delle file nei vertici regolari e quella sulla giunzione. Zero gradi indica due spigoli opposti allineati sul piano tangente. La deviazione esclude i poli e i bordi. Controlla anche gli incroci e la silhouette.
5. Se le dita o il naso perdono dettaglio, apri **Densità e flusso**. **Densità originale** segue la concentrazione dei triangoli, **Curvatura** le variazioni della superficie in rapporto alla dimensione prevista dei quad. Il profilo Character porta entrambe a 0,85. Se la scultura è rumorosa riduci la prima. Dipingi le zone importanti per imporre una preferenza locale.

![Comandi del pannello QuadraFit in Blender 5.2.2](docs/adaptive.png)

La densità è una stima geometrica. Il sistema può concentrare vertici anche su una cucitura molto fitta. Dita già fuse, palpebre e contorno delle labbra richiedono un controllo ravvicinato. Per un anello anatomico preciso usa i tratti **Anelli** o una griglia di partenza con i loop voluti. Verifica la deformazione con il rig prima di animare.

## Rifinitura dei flussi

Scegli **Character** o **Ottimale** e premi **Retopologia completa**. Per un busto simmetrico scegli **X** dopo aver applicato il profilo. La rifinitura scorre lungo le file di spigoli della griglia finale, dopo gli eventuali anelli del viso e prima di trasferire UV e pesi. Non richiede un motore o un comando separato.

![Confronto delle stesse file su una manica piegata a 90 gradi](docs/fairing.png)

*La prova della versione 0.14 usa 560 quad. Le fasce evidenziano le stesse file della manica in due versioni. Il disegno mostra la flessione a 90°. I valori sotto ciascun disegno misurano la regolarità in posizione di riposo.*

**Scarto fra spigoli** misura quanto cambiano le lunghezze lungo le file. Per ogni coppia si divide la differenza assoluta per la somma delle due lunghezze. Un valore basso indica passaggi graduali. Una zona più densa sul naso può comunque avere spigoli più corti di quelli sulla fronte.

QuadraFit esegue fino a sette passi. Se lo spostamento supera le tolleranze, riprova al 65%. Se anche la seconda prova fallisce, conserva la griglia precedente.

### Come controllare il risultato

1. Leggi **Deviazione file** e **95° percentile**. Il primo valore è la media degli angoli di deviazione sul piano tangente. Il secondo è il valore sotto il quale ricade il 95% delle misure. Una media bassa può nascondere una piega localizzata. I poli e i vertici di bordo sono esclusi.
2. Quando compare **Flusso finale**, confronta i valori prima e dopo la rifinitura. Se l’algoritmo scarta la variante, rimane la griglia precedente. Il passaggio richiede almeno quattro passi di **Rilassamento**. Si arresta sulle griglie già regolari o con problemi geometrici e viene saltato con guide attive o conservazione degli spigoli netti.
3. Controlla **Patch e flussi** da davanti, di lato e in tre quarti. In Edit Mode scegli un quad vicino a un gomito e usa **Flussi del quad attivo**. Le file devono accompagnare la piega. Esamina i poli e verifica che le parti interne non si schiaccino quando ruoti il braccio.
4. Sul tuo rig prova almeno la posizione di riposo, una posa intermedia e la flessione massima prevista. Controlla anche il lato opposto. Un angolo basso da solo non dimostra che la mano o la spalla si deformino bene.

La rifinitura muove i vertici senza cambiare i collegamenti. Mantiene fermi contorni aperti, poli, confini tra materiali e anelli facciali generati con la fascia adiacente. Se un loop segue il percorso sbagliato, usa le guide o disegna gli anelli sulla scultura. [Metodo, fonti e prove](TESTS.md#rifinitura-delle-file)

## Controllare il profilo e le articolazioni

![Circuiti del viso, del collo e della spalla su un manichino di prova](docs/anatomy.png)

*Proiezioni della mesh sintetica prodotta in Blender. Nelle prime due viste sono evidenziati solo gli anelli anatomici. La terza mostra anche gli altri percorsi e le regioni dell’analisi.*

1. **Controlla il naso di profilo.** Sulla figura intera in posa A seleziona **Rig automatico → Bipede FK**. Lascia **Mento** a zero per stimare il profilo. Con un valore manuale usi i riferimenti del modello parametrico. Dopo il calcolo, confronta di lato la punta del naso, la posizione delle labbra e il profilo sotto la mandibola con la sorgente.
2. **Controlla collo e ascelle.** In **Patch e flussi** passa da **Flussi** a **Insieme**. Cerca sei anelli al collo e quattro intorno a ciascuna spalla. I circuiti del volto sono rosa, quelli del corpo ambra. Le linee azzurre sono percorsi aperti. I vecchi risultati FK vanno rigenerati per avere le nuove etichette. Esci dall’anteprima e prova le pose sul rig.
3. **Per conservare i dettagli della scultura**, torna all’originale e applica **Ottimale** o **Character**. Imposta il budget dopo il preset, per esempio 30.000. Sulle superfici frammentate che richiedono una ricostruzione a volume il motore automatico torna a confrontare la griglia con la superficie originale. Il passaggio richiede almeno quattro passi di rilassamento, un guscio chiuso semplice, nessuna guida attiva e spigoli netti disattivati. Può recuperare il rilievo esterno di un orecchio, ma non può riaprire un foro già chiuso dal volume.
4. **Per verificare il viso**, ripeti il calcolo con **Character → Simmetria X → Centro mesh**, prima senza e poi con **Anelli occhi e bocca**. Il profilo X riflette il lato positivo. Se vuoi mantenere le asimmetrie usa **Asimmetrica** e prepara le fasce manualmente. I due profili automatici producono una nuova griglia e non aggiungono il rig FK.

## Anelli del viso

Dalla versione 0.16 il motore cerca la rientranza delle orbite su tre sezioni verticali del viso e la linea delle labbra sotto il naso. Se la stima delle orbite è incerta usa le proporzioni precedenti. L’altezza degli occhi e quella della bocca restano regolabili. I quattro angoli della superficie interna hanno più spazio per la piega durante il sorriso o la chiusura parziale delle palpebre.

1. Parti da un personaggio intero con la testa in alto lungo **Z locale**, il viso verso **−Y locale** e il naso sul piano di simmetria. Scegli **Character** e poi **Simmetria → X**. Usa **Centro mesh** se gli estremi del corpo sono equidistanti dal naso. Se hai centrato l’origine sul naso, usa il piano dell’origine.
2. Lascia attivo **Anelli occhi e bocca** e premi **Retopologia completa**. Il pannello sul risultato indica quanti giri di quad sono stati inseriti per occhio e per la bocca.
3. Premi **Patch e flussi** in Object Mode. Segui le fasce turchesi attorno alle orbite e quelle rosa intorno alle labbra. Esci dall’anteprima. In Edit Mode seleziona un quad sulla fascia e premi **Flussi del quad attivo** per verificare il percorso.
4. Se la posizione è imprecisa, torna alla scultura, apri **Viso · Z su, fronte −Y** e correggi **Semidistanza occhi**, **Altezza occhi** o **Altezza bocca** prima di ricalcolare. Prova **Curva del sorriso** a zero per una bocca dritta. Un valore negativo abbassa gli angoli.

![Anelli del viso su una griglia di prova, a riposo e con occhi socchiusi e sorriso](docs/face-rings.png)

*Griglia sintetica vista di fronte. A destra sono combinate le deformazioni di prova sugli occhi e sugli angoli della bocca. I colori evidenziano solo le regioni ricostruite, comprese le superfici centrali. In Blender anche il resto della mesh appare suddiviso in patch.*

La stima si basa sulla forma della testa e sulla sporgenza del naso. Serve un solo guscio chiuso, privo di fori passanti e interamente a quad dopo la prima fase. Cappelli, occhiali, musi lunghi o una testa isolata possono impedire il riconoscimento. Se compare **Griglia conservata** resta la retopologia di base. Controlla gli assi, leggi il motivo nel pannello e, se i campioni sono insufficienti, aumenta il budget.

Gli anelli possono aggiungere fino all’8% di facce alla prima griglia e aumentare il numero di poli. Per confrontare le soluzioni ricalcola sull’originale con **Anelli occhi e bocca** disattivato. Verifica le pieghe con le tue pose. Il profilo Character lascia la superficie chiusa, senza apertura delle palpebre, cavità orale o rig facciale. Le deformazioni illustrate fanno parte dei test.

## Patch e flussi

In **Object Mode** seleziona la mesh a quad e apri **N → QuadraFit**. Imposta **Passo** prima di premere **Patch e flussi**. Prova **5** su una manica e **9** su un personaggio denso. Aumenta il valore per distanziare i tracciati paralleli. Per ricalcolarli esci dall’anteprima, cambia il passo e riaprila.

| 1 · Flussi | 2 · Insieme | 3 · Patch |
| --- | --- | --- |
| [![Anelli e percorsi aperti](docs/main-flow.png)](docs/main-flow.png) | [![Percorsi e regioni sulla stessa mesh](docs/main-both.png)](docs/main-both.png) | [![Regioni senza tracciati](docs/main-patches.png)](docs/main-patches.png) |
| Segui gli spigoli evidenziati. | Controlla se i flussi delimitano le regioni previste. | Esamina l’estensione delle singole regioni. |

- **Ambra** indica un anello chiuso. **Azzurro** indica un percorso aperto. Su una manica cerca anelli che circondano il gomito e percorsi longitudinali che seguono il braccio.
- **Rosa** identifica gli anelli chiusi di occhi e bocca riconosciuti tramite le fasce generate da QuadraFit. Su una mesh importata priva di questi dati, controlla il contorno seguendo le linee ambra.
- Le **patch** si espandono tra i percorsi principali. Le regioni grandi possono suddividersi ancora. Il grigio segnala le facce diverse dai quad. Se non ci sono percorsi idonei si apre direttamente la vista **Patch**.

Da 3.500 facce in su la griglia completa parte nascosta. Attiva **Griglia dei quad** per verificare i singoli spigoli. Le tre viste usano la stessa analisi. I colori descrivono la connettività della mesh e non assegnano parti anatomiche.

### Controllo locale

Premi **Esci da patch e flussi**. Premi **Tab**, attiva la selezione facce con **3** e clicca su un solo quad. Premi **Flussi del quad attivo**. Il bianco indica il quad iniziale. Rosso e azzurro seguono le due file che attraversano i lati opposti del quad. Sui bordi aperti, sugli spigoli netti e ai cambi di materiale i tracciati si fermano.

![Due fasce sullo stesso oggetto](docs/strips.png)

La vista usa una copia temporanea della mesh di base. Esci dall’anteprima prima di modificare, salvare o esportare. La visualizzazione legge le facce esistenti. Per un personaggio controlla il percorso degli anelli attorno a occhi e bocca, le pieghe di gomiti e ginocchia e le deformazioni nelle pose effettive. Una patch colorata da sola non certifica la qualità per l’animazione.

### Cuciture e flussi chiusi

Vuoi controllare se una fila di quad gira intorno a una manica? In **Edit Mode** seleziona un quad tra due cuciture. Lascia attivo **Ferma flussi alle cuciture** e premi **Flussi del quad attivo**. Leggi il conteggio nel pannello a destra. Premi **Esci da patch e flussi**, disattiva l’opzione e ripeti sullo stesso quad.

| Cuciture rispettate · 6 quad | Cuciture attraversate · 24 quad |
| --- | --- |
| [![Flusso rosso aperto fra due cuciture](docs/sleeve-panel.png)](docs/sleeve-panel.png) | [![Flusso rosso chiuso attorno alla manica](docs/sleeve-loop.png)](docs/sleeve-loop.png) |

Nella manica di prova la fascia rossa prosegue sul retro nella seconda vista. Quella azzurra va da un orlo all’altro e rimane aperta con 18 quad. Il **quad bianco** entra una volta nel conteggio di ciascuna fascia. **Aperto** descrive il percorso evidenziato. Può bastare una cucitura per fermarlo anche su una superficie integra.

- Per indicare un confine, in selezione spigoli usa **Ctrl+E → Mark Seam**. Il comando di anteprima legge questi segni anche quando forma le patch. Una discontinuità delle coordinate UV da sola non equivale a un segno manuale.
- In **QuadraZone** lascia attivo **Rispetta cuciture UV** se gli orli sovrapposti devono restare separati con **Collega bordi coincidenti**. I vertici già condivisi rimangono condivisi. La copia estratta conserva le UV, le cuciture marcate, gli spigoli netti e le guide di flusso degli spigoli inclusi.
- Per pulire la parte mantieni **Non saldare cuciture** in [QuadraClean](QUADRACLEAN.md#una-copia-su-cui-lavorare). Dopo una nuova retopologia verifica di nuovo i flussi. La ricostruzione cambia gli spigoli e può richiedere nuove marcature.

## Se QuadriFlow si blocca dopo la separazione

1. Nell’Outliner seleziona la parte estratta, per esempio *Giubbotto*. Se esiste già un risultato con suffisso *_Quad*, riparti dalla parte precedente per conservare i dettagli.
2. In **N → QuadraFit** premi **Abiti**. Il profilo prepara 4.000 quad, Flusso organico, Asimmetrica, UV, bordi aperti, controllo topologico e ricostruzione volumetrica disattivata. Verifica gli orli, aumenta il budget per dettagli piccoli.
3. Premi **Retopologia completa**. Il calcolo prova a recuperare le parti aperte in modalità asimmetrica. Una richiesta esplicita di simmetria nel nuovo flusso resta vincolante. Se il piano manca la parte, correggi il piano o scegli Asimmetrica.
4. Se la texture mostra linee lungo le isole UV, usa [Ripristina texture](QUADRACLEAN.md#ripristinare-il-colore-dopo-il-remesh) sul risultato.

| Messaggio | Interpretazione |
| --- | --- |
| Bordo lontano dal piano | Un bordo del risultato è troppo lontano dal piano per saldarlo senza rischiare di spostare un orlo. Una manica singola va normalmente lavorata in Asimmetrica. |
| Topologia cambiata (1, −5, 1) → (1, −4, 2) | Il risultato ha ancora una componente. La caratteristica di Eulero è cambiata e i contorni sono passati da uno a due. Mantieni il controllo topologico. Controlla fori, contatti e aperture sulla parte estratta. |
| Recupero · Asimmetrica | Il primo calcolo è fallito. QuadraFit è ripartito dalla geometria completa della parte, con controllo topologico attivo, senza tagliare o riflettere la forma. Il pannello indica il motore riuscito. |

Il recupero è previsto sulle superfici aperte. Se anche il recupero fallisce, torna alla selezione e usa **Seleziona buchi interni**. Verifica che strati distinti non condividano vertici. Una chiusura automatica di fori reali può cambiare la topologia prima della verifica del risultato.

| Modello | Punto di partenza |
| --- | --- |
| Corpo, mani, viso | Character per il calcolo generico. Tracciati e verifica in posa per i loop anatomici. |
| Giacca e pantaloni | Abiti. Separa le parti che devono muoversi indipendentemente. |
| Foglie e petali | Foglie, 900 quad per elemento. Controlla le superfici sottili. Il volume può saldare foglie adiacenti. |
| Strumenti, orologi e case | Solidi geometrici. Mantieni separati ingranaggi, lancette, infissi e pezzi mobili. Controlla fori e profili. |

## Prima retopologia

1. Usa Blender 4.3 o successivo. In **Edit → Preferences → Get Extensions**, apri il menu in alto a destra, scegli **Install from Disk** e seleziona lo ZIP ancora compresso. Su Mac, se Safari ha estratto il file, riscaricalo disabilitando l'apertura automatica dei file sicuri. Dopo un aggiornamento riavvia Blender e verifica che QuadraFit sia attivo.
2. Per un file GLB usa **File → Import → glTF 2.0**. In **Object Mode** seleziona la mesh, porta il mouse nella vista 3D e premi **N → QuadraFit**. Se hai selezionato un oggetto vuoto, scegli la mesh figlia nell'Outliner.
3. Per una scultura di personaggio senza generazione del rig premi **Character**. Lascia **Simmetria → Asimmetrica**, **Ripara mesh sulla copia** e **Ricostruzione → Automatica**. Modifica **Quad desiderati** dopo aver applicato il profilo.
4. Premi **Retopologia completa** una sola volta. Il calcolo usa un secondo processo locale di Blender. Segui la barra di stato. **Esc** interrompe il lavoro. La sorgente resta nella scena.
5. Con il nuovo oggetto selezionato premi **Alterna reticolo e solido**. Osserva il profilo da più angoli, soprattutto mani, palpebre e contatti con gli abiti. Per rifare la prova seleziona di nuovo la sorgente nell'Outliner.
6. Per impostazione iniziale il render usa la sorgente. **Alterna mesh nel render** cambia quale delle due mesh viene renderizzata. Controlla le icone della camera se hai creato più versioni. Per esportare solo la retopologia selezionala e usa **Selected Objects** nelle opzioni di esportazione.

Se hai più oggetti, selezionali e attiva **Tutte le mesh selezionate**. Con tre oggetti e 6.000 quad il budget complessivo è circa 18.000. Ogni oggetto riceve una mesh distinta. Esc conserva gli oggetti già elaborati.

## Selezionare abiti e superfici con QuadraZone

[Scarica QuadraZone 1.4.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadrazone-1.4.2.zip) e [QuadraFit 0.19](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadrafit-0.19.0.zip). In **Edit → Preferences → Get Extensions → Install from Disk** installa separatamente i due ZIP compressi e abilita le due estensioni. Riavvia Blender dopo l'aggiornamento. QuadraZone funziona anche da solo per selezionare ed estrarre. Per questo flusso bastano Blender e le due estensioni, senza motore AI né installazione di Python.

![Schema di una giacca con la mappa, il primo clic sul busto e la manica aggiunta alla selezione](docs/zone.svg)

1. Seleziona una mesh in posa di riposo. Apri **N → QuadraZone → Mappa densità**. Il rosso mostra le fasce fitte, il blu le superfici più rade. Il calcolo usa la mesh di base. Per una vista coerente disattiva temporaneamente le deformazioni visibili o lavora su una copia con modificatori applicati.
2. Clicca sulla superficie liscia della coscia o al centro di un pannello della giacca. La selezione arancione segue la superficie anche dietro. Ruota la vista per controllarla. Premi **D** per nascondere la mappa e lasciare la selezione.
3. Con **Mantieni selezione** attivo clicca su altre zone per aggiungerle. **Ctrl + clic** sottrae una zona. Su Mac usa Control. **Backspace** annulla l’ultima modifica e **Esc** annulla l’anteprima. Disattiva **Mantieni selezione** per sostituire con clic e aggiungere con Maiusc.
4. Premi **Invio** e correggi le facce in Edit Mode. Scrivi un nome, per esempio *Pantaloni*. **Estrai copia** crea un oggetto statico con materiali e mappe UV. **Estrai e retopologizza** crea anche una mesh a quad con Flusso organico, trasferimento della UV attiva e ricostruzione volumetrica disattivata. Il pulsante usa almeno quattro passi di rilassamento. Per regolare anche la simmetria usa **Estrai copia**, poi apri QuadraFit.
5. Con **Torna al modello** riparti dalla sorgente per un altro capo. Le copie restano nell'Outliner, inizialmente escluse dal render. Se vuoi elaborarle insieme selezionale e attiva **Tutte le mesh selezionate** in QuadraFit. Il budget vale per ogni oggetto.

### Continuare una selezione

Con **Mantieni selezione** attivo, seleziona il davanti della giacca. Premi **Invio**. Resta in **Edit Mode**, modifica anche materiali, cuciture o collegamento dei bordi nel pannello e premi **Continua selezione**. Clicca sulla manica. Le facce della giacca restano selezionate. Premi **Invio** per confermare tutto.

![Continua selezione su una griglia di 520 facce con 260 facce già selezionate](docs/resume.png)

Durante l’anteprima puoi anche cambiare le impostazioni seguenti senza interrompere i clic. Agiscono sul prossimo clic. Se l’ultima zona è troppo estesa premi **Backspace**, correggi il valore e ripeti il clic.

| Tasto | Effetto |
| --- | --- |
| + / − | Alza o abbassa la soglia di 0,03 |
| [ / ] | Riduce o aumenta la piega minima di 5° |
| ↑ / ↓ | Aumenta o riduce la chiusura delle interruzioni di una fila |
| H | Include i buchi interni compatibili con le impostazioni attuali |

In Edit Mode contano anche le facce selezionate manualmente. Se il modello è già tutto arancione, deseleziona le facce prima di iniziare. **Esc** ripristina la selezione precedente alla sessione e scarta le regolazioni da tastiera.

### Recuperare i buchi nella selezione

| Prima · tre zone interne escluse | Dopo · il taglio in alto rimane aperto |
| --- | --- |
| ![Selezione incompleta](docs/holes-before.png) | ![53 facce aggiunte](docs/holes-after.png) |

**Se vedi le facce ma non sono selezionate** premi **Invio** per confermare il clic. In **Edit Mode** attiva la selezione facce con **3** sulla fila superiore della tastiera. Con un solo oggetto in modifica, scegli **N → QuadraZone → Seleziona buchi interni**. Lo stesso [pulsante appare in QuadraFit](docs/holes-fit.png) quando è attivo QuadraZone 1.4.2. Funziona anche con una selezione fatta a mano. Puoi annullare l’operazione dal menu **Edit → Undo**.

- Durante **Seleziona con clic** o **Mappa densità** usa **H** per provare il riempimento, **Backspace** per annullarlo e **Invio** per confermare. Fuori dall’anteprima H mantiene la normale funzione di Blender e nasconde la selezione.
- **Area foro max (%)** limita ogni zona rispetto all’area della selezione adiacente. Parti da **10**. Se una zona è troppo grande, aumenta gradualmente il limite e controlla anche il retro. Su un oggetto chiuso una zona piccola completamente circondata può anche essere un dettaglio voluto.
- Le facce nascoste, i bordi aperti, gli spigoli ambigui e le barriere attive di materiali e cuciture bloccano il recupero. Una fessura collegata al bordo va prima chiusa nella selezione con **Maiusc + clic** o aggiungendo a mano le facce di collegamento.

**Se hai già estratto il giubbotto e manca proprio la superficie**, passa a **Object Mode** sulla parte estratta. Apri **N → QuadraFit**. Attiva **Ripara mesh sulla copia**, scegli **Chiudi piccoli fori → Solo QuadraZone**, **Flusso organico** e **Ricostruzione → Disattivata**. Premi **Retopologia completa**. Se hai reimportato la mesh e il collegamento al modello originale è andato perso, scegli **Anche altre mesh**. **Dimensione max (%)** parte da **5** e misura la diagonale del foro rispetto alla diagonale della parte.

**Per fare tutto insieme** lascia attivi **Solo QuadraZone** e **Recupera facce interne**. Con **Estrai e retopologizza** la copia recupera dapprima le facce disponibili con le loro UV, entro il limite di area. Poi QuadraFit tenta di riparare i piccoli fori geometrici ancora presenti. Il conteggio delle facce recuperate e dei fori chiusi appare sul risultato quando interviene la correzione. La selezione sulla sorgente resta invariata. **Estrai copia** da solo continua a copiare solo le facce selezionate.

Per conservare un’apertura intenzionale, per esempio un’asola, scegli **Chiudi piccoli fori → Disattivato** ed evita il riempimento manuale in quella zona. La modalità disattivata esclude anche il recupero automatico del comando combinato. Un’apertura ampia, piegata o attraversata da un altro strato può richiedere una correzione manuale. I fori geometrici privi delle facce originali richiedono anche un controllo della texture.

### Se il colore arancione supera la cucitura

| Cosa osservi | Regolazione da provare |
|---|---|
| La zona oltrepassa l'orlo | Annulla l’ultimo clic con Backspace e premi **−** per abbassare la soglia di 0,03. Con ↑ aumenta **Chiudi interruzioni** da 3 a 4 e riprova. |
| Il pannello si spezza in troppe parti | Premi **+** per alzare la soglia. Unisci i pezzi con Maiusc. Per ignorare le pieghe usa 180°. |
| Vuoi solo la zona prima della fascia rossa | Porta **Chiudi interruzioni** a 0 e clicca nella parte blu. Con valori positivi le fasce vengono spartite tra le zone vicine. |
| Il modello ha una densità uniforme | Usa materiali, pieghe oppure seleziona un anello chiuso di spigoli in Edit Mode e scegli **Ctrl + E → Mark Seam**. Lascia attivo **Rispetta cuciture UV**. |
| La selezione si ferma su ogni isola UV | Attiva **Collega bordi coincidenti**. Se i lembi sovrapposti devono restare distinti disattivalo. Con **Separa materiali** attivo il clic resta nel materiale corrente. |
| La copia manca di piccoli dettagli | Aumenta il budget, controlla il contorno e riprova. Per conservare esattamente il bordo estratto usa la copia senza retopologia. |

La soglia è relativa alla distribuzione delle facce nell'oggetto. A 1 la barriera di densità è disattivata. La procedura cerca confini geometrici. Una stampa sulla texture da sola non crea un bordo. Strati interni, abiti sovrapposti e orli irregolari richiedono controllo. Le parti restano separate, senza rig. I bordi di retopologie indipendenti possono avere numeri di vertici diversi. Controlla gli incastri e raccorda manualmente le parti che devono essere continue.

## Distribuire i quad in base alla densità

**Soglia densità** in QuadraZone decide dove si ferma il clic. **Densità originale** in QuadraFit regola la distribuzione dei vertici del risultato. A 0 la concentrazione iniziale è ignorata. Prova **0,75** con **Rifinitura e output → Rilassamento 4–8** e **Densità e flusso → Intensità densità 2**. Una densità forte può riprodurre rumore e aumentare la distorsione. Per guidare solo il volto o i polsi usa la densità dipinta.

![Due griglie reali da 600 quad. La zona verde contiene 171 vertici senza influenza e 181 con influenza massima](docs/density.svg)

Nella prova storica della versione 0.11 il lato destro della griglia di ingresso è più fitto. Con QuadriFlow, un tentativo, otto passi di rilassamento e intensità 4, il quarto destro passa da 171 a 181 vertici senza cambiare il numero di quad. L'effetto è una preferenza del rilassamento e della scelta tra candidati. Dipende da forma, budget, bordi e qualità. Non introduce suddivisioni selettive a ogni fascia rossa. Con rilassamento zero manca lo spostamento dei punti. Il metodo Bipede FK segue il proprio schema di anelli.

## Simmetria X e smooth

![La metà positiva viene calcolata e riflessa con una sola fila di vertici sul piano](docs/mirror.svg)

1. Per un corpo intero scegli **Character → Simmetria → X**. Guarda gli assi locali. La geometria della metà **+X** viene riflessa verso −X. Per preservare tasche diverse o una manica sola scegli **Asimmetrica**.
2. Scegli **Origine locale** se lo zero locale coincide con la linea centrale. Altrimenti prova **Centro mesh**, a metà degli estremi sull'asse scelto. Su una posa sbilanciata conviene posizionare manualmente l'origine. Anche Y e Z usano lo stesso metodo.
3. Parti da due o tre tentativi e mantieni il controllo topologico. Il riquadro del risultato mostra le coppie. Se il calcolo fallisce, verifica aperture e sovrapposizioni, controlla il piano e aumenta il budget. Su un volume chiuso connesso attraversato dal piano, il controllo confronta prima la metà positiva e poi la sua copia riflessa. Se le aperture differiscono sui due lati, il pannello segnala la variazione della firma topologica. Le UV e i materiali vengono campionati sui due lati della sorgente.
4. **Rifinitura e output → Smooth geometrico → Automatico** aggiunge un modificatore Subdivision Surface Catmull-Clark di livello 1 ai risultati fino a 1.500 quad senza spigoli vivi. **Sempre** forza un livello anche sopra la soglia. **Disattivato** conserva la base. Il modificatore è reversibile e può arrotondare i bordi o ridurre il volume. Esamina la silhouette e attivalo solo se utile. Il conteggio e le misure riguardano la mesh di base. Un livello di suddivisione di una mesh di soli quad quadruplica le facce valutate. Il profilo Bipede FK usa i propri modificatori.

## Ricostruire una parte da una foto

Per esempio, per rifare la mano sinistra di un personaggio, prepara una foto della sola mano sinistra nella stessa posa e vista del modello. Usa preferibilmente un **PNG trasparente** con un margine libero su tutti i lati. Vanno bene anche JPG o WebP con sfondo uniforme e ben distinto dal soggetto, fino a 32 megapixel. Una foto della figura intera produrrebbe un personaggio intero in miniatura al posto della mano.

### Preparare il motore una volta

Il pannello **N → QuadraFit → Parti e ricostruzione AI** funziona anche senza rete per individuare, selezionare e separare le parti. Per creare nuova geometria installa il motore.

1. Installa **Python 3.12** a 64 bit da [python.org](https://www.python.org/downloads/). Sono supportate anche le versioni 3.11 e 3.13 con `venv` e `pip`. Su Mac apri anche **Install Certificates.command** nella cartella di Python in Applicazioni e riavvia Blender.
2. In Blender consenti temporaneamente **Edit → Preferences → System → Network → Allow Online Access**. Seleziona una mesh, premi **Installa TripoSR locale** e conferma. Servono circa 1,5 GB liberi e una piattaforma per cui siano disponibili i pacchetti binari di ONNX Runtime, NumPy, Pillow e scikit-image. La compatibilità macOS dipende anche dalla versione del sistema e dal processore.
3. Il plugin installa le librerie da PyPI in un ambiente separato e scarica circa 436 MB di pesi da Hugging Face in `~/.quadrafit/triposr-v1`. Controlla la barra di stato. Quando compare **Reference** puoi disabilitare l'accesso a Internet. Per le ricostruzioni il processo usa la CPU locale. La foto e la mesh restano sul computer.

Se Blender non trova Python, dal Terminale nella cartella del progetto puoi eseguire `python3.12 -I quadrafit/triposr_worker.py --setup`. Se hai soltanto lo ZIP, estrai una seconda copia ed esegui `python3.12 -I triposr_worker.py --setup` nella cartella che contiene quel file. Il comando permette anche di ripetere l'installazione e verificare i pesi. In caso di errore SSL verifica i certificati di Python. Per liberare spazio dopo la disinstallazione, chiudi Blender e rimuovi solo la cartella `triposr-v1` indicata sopra.

### Selezionare la zona

1. Lavora su una **mesh singola** nella posa di riposo con le shape key di espressione a zero. La procedura considera la geometria di base, prima dei modificatori. Per un bipede senza pesi usa una posa A o T con piedi separati, Z locale in alto, fronte verso −Y e braccia staccate dal busto.
2. Premi **Individua parti**. Il pannello indica se ha usato i pesi dei gruppi riconosciuti o una stima dalle proporzioni. Puoi ottenere fino a 15 zone. Testa, busto e bacino sono centrali. Braccio, avambraccio, mano, coscia, gamba e piede sono distinti per lato anatomico.
3. Scegli **Mano sinistra → Seleziona**. In Edit Mode aggiungi o togli facce, lasciando alcune file di raccordo attorno al difetto. Puoi anche selezionare direttamente le facce senza alcun riconoscimento automatico. **Assegna alla parte** aggiorna le etichette delle facce selezionate. Per togliere una faccia da una zona assegnala alla zona confinante. **Individua parti** ricalcola tutte le etichette e sostituisce le correzioni.
4. In alternativa usa **Dividi copie** in Object Mode e clicca il pezzo da rifare. Per distinguere le parti a colori imposta **Solid → Color → Object** nelle opzioni della vista. Sono copie statiche con materiali e UV attiva, separate lungo i confini. Possono avere bordi aperti. Il comando conserva il collegamento alle facce del personaggio completo. Se ne cambi la geometria, ripeti la divisione dalla sorgente.

Per vestiti separati, mani sovrapposte, proporzioni insolite o soggetti in posa, controlla il contorno a mano. Il riconoscimento delle zone usa regole geometriche e pesi, mentre l'IA ricostruisce il volume dalla foto.

### Generare e confrontare

1. Scegli **Reference** e la vista da cui è stata presa l'immagine. Prova **96³**, oppure **64³** per una bozza. A 128³ e 160³ aumentano tempo e memoria, senza garanzia di dettagli più fedeli. Premi **Ricostruisci da immagine**. In Edit Mode contano le facce selezionate. In Object Mode conta la parte del menu o il pezzo separato attivo. Procedi con una parte e una foto per volta. **Esc** interrompe il processo.
2. La superficie triangolare **TripoSR** è un oggetto separato, inizialmente escluso dal render. Guarda i colori in **Material Preview**. Controlla l'allineamento davanti e di lato. Usa **G**, **R** e **S** per spostare, ruotare e scalare il pezzo. Con **Alt+Z** puoi vedere le sovrapposizioni.
3. Prova **Intensità 0,55** e **File di raccordo 4**, quindi **Adatta su copia**. Il comando avvicina la superficie interna della selezione alla nuova forma e mantiene fisso il bordo condiviso. Ottieni una copia del personaggio intero con la topologia, i materiali, le UV e i pesi di partenza. La copia usa il rig esistente. Per il rig Bipede FK il plugin ripete le otto prove di deformazione.
4. Trascina **Prima / dopo** per dosare la shape key. Controlla il profilo, le giunzioni, la texture e le tue pose reali. Riesegui **Verifica deformazioni** dopo aver cambiato il cursore. **Usa revisione nel render** abilita la copia. **Torna alla sorgente** permette di ripartire dalla versione precedente. Per esportare seleziona solo la versione desiderata e il suo rig.

**Limiti della singola immagine**. TripoSR stima il retro e può confondere dita, palpebre, orecchie e parti sottili. La nuova superficie ha colori per vertice. La copia adattata mantiene la vecchia texture. Lo spostamento dei vertici conserva i collegamenti esistenti, quindi non separa dita fuse, non aggiunge cavità né crea da solo un rig facciale. Per cambiamenti strutturali usa la superficie generata come riferimento per una nuova retopologia e controlla i raccordi prima dell'animazione.

## Scegli il profilo

| Profilo | Obiettivo per oggetto | Impostazioni | Quando usarlo |
| --- | ---: | --- | --- |
| **Ottimale** | 6.000 quad | 2 tentativi, 6 passi, volume automatico | Prima prova, oggetti misti e sculture generiche |
| **Character** | 16.000 quad | 2 tentativi, 8 passi, densità e curvatura 0,85, UV e pesi | Personaggi e superfici morbide con dettagli irregolari |
| **Solidi** | 4.000 quad | 3 tentativi, spigoli vivi, nessun rilassamento, volume disattivato | Spigoli netti, pannelli e fori da mantenere |

I profili attivano materiali, contorni aperti, riparazione e controllo topologico. Il target è indicativo. Il numero di tentativi regola le varianti interne. Il calcolo può fermarsi prima se la griglia soddisfa i controlli. Trovi la riparazione e la ricostruzione in **Superficie e contorni**. Per Character, se serve una ricostruzione volumetrica, si parte da 296 voxel sul lato maggiore.

## Animare un personaggio con Bipede FK

**Quando usarlo.** È pensato per un bipede stilizzato in posa A con braccia distanti dal busto, gambe e mani riconoscibili e dita lunghe unite. Usa una singola mesh a figura intera. Controlla gli assi locali dell'oggetto. Z punta in alto e il viso guarda verso −Y. Se necessario, orienta il personaggio e applica rotazione e scala su una copia con **Ctrl+A → Rotation & Scale**.

1. Seleziona la scultura in **Object Mode**. Premi **N → QuadraFit → Rig automatico → Bipede FK**. Per un modello con mani a manopola prive di pollice, disattiva **Pollici separati**.
2. Premi **Retopologia completa**. Il profilo imposta un budget di 14.500 quad. Il motore seleziona un livello discreto in funzione del target. Le diramazioni dei pollici cambiano il totale. Durante la creazione del rig Blender può fermarsi per alcuni secondi.
3. Il pannello riporta otto prove. Un segno di spunta indica che per quella posa i controlli geometrici sono passati. Le percentuali misurano il minimo e il massimo delle lunghezze degli spigoli rispetto al riposo. Per esempio 60%–140% indica una compressione e un allungamento massimi del 40%. Gli avvisi segnalano incroci tra facce separate, quad concavi o spigoli fuori dall'intervallo 50–150%.
4. Premi **Seleziona anelli anatomici** per controllare occhi, bocca, collo, spalle, gomiti, polsi e ginocchia in Edit Mode. Premi **Tab** per tornare alla mesh. Se gli anelli del volto sono fuori centro, seleziona la sorgente e ritocca **Riferimenti del volto** prima di ricalcolare. Il mento usa la scala normalizzata da −1 ai piedi a +1 in cima alla testa. Zero attiva la stima. Altezza occhi e bocca usano il riferimento del volto prima dell'adattamento, con mento a 0,45 e sommità a 1.
5. Con la nuova mesh selezionata usa **Alterna mesh nel render**. Poi premi **Entra in Pose Mode**. Seleziona l'osso `forearm.L`, premi **R X X 45 Invio** per fletterlo sull'asse locale. Per annullare la rotazione usa **Alt+R**. Per animare, inserisci un fotogramma chiave di rotazione con **I**, sposta la timeline, ruota l'osso e inserisci la seconda chiave.
6. Dopo le modifiche a pesi o ossa, torna in Object Mode, seleziona il corpo e premi **Verifica deformazioni**. La prova lavora su copie temporanee. Controlla anche la sequenza che hai creato, inclusi i fotogrammi intermedi.

**Cosa ottieni.** Lo scheletro FK controlla bacino, busto, testa, arti, mani, piedi e pollici opzionali. Otto shape key correttive, oltre a Basis, rispondono alla rotazione X locale positiva di avambracci, gambe e braccia. Per animare altri movimenti puoi aggiungere chiavi correttive o vincoli. Il risultato ha nuovi pesi e uno scheletro indipendente dal rig della sorgente.

**Limiti.** Il motore ricostruisce un unico guscio che comprende vestiti e pelle. Occhi e labbra hanno anelli concentrici chiusi, senza bulbi separati, palpebre apribili o cavità orale. Le dita lunghe di ogni mano restano unite. Per recitazione facciale, prese articolate e vestiti simulati serve lavoro dedicato. Le pose T, gli arti sovrapposti, le proporzioni molto lontane da quelle umane e le mani appoggiate sul corpo possono produrre un errore oppure un adattamento impreciso. Per modelli generici usa **Character** e le patch manuali. Esamina le cuciture delle UV e fai un bake se necessario.

[Leggi le fonti e il metodo di verifica delle deformazioni](ANIMAZIONE.md)

## Se compare “Mesh non manifold”

Uno spigolo condiviso da più facce è un possibile difetto. Anche un punto isolato o due superfici unite solo in un vertice possono produrre l'avviso con **zero spigoli problematici**. Il conteggio può riferirsi al risultato intermedio di un motore.

- **Seleziona difetti** evidenzia i problemi visibili sulla mesh di base. Premi Tab per tornare in Object Mode. Una selezione vuota è possibile se il difetto nasce durante il calcolo o dopo un modificatore.
- Con **Ripara mesh sulla copia** attivo, QuadraFit corregge la copia e ripulisce anche i risultati intermedi prima del controllo. Il pannello mostra gli interventi sulla soluzione scelta.
- **GLB spezzato in molte parti**. Prova Character con ricostruzione automatica. Molte cuciture coincidenti possono dividere una superficie apparentemente continua. Se il modello è una scultura solida e il riconoscimento automatico non interviene, prova **Volume**.
- **Lamine, abiti separati o fori intenzionali**. Scegli il profilo **Abiti** o **Foglie** e lascia la ricostruzione disattivata. La ricostruzione volumetrica può saldare parti vicine, chiudere aperture ed eliminare dettagli interni. Per parti indipendenti conviene elaborare oggetti distinti.
- **Dita fuse o pieghe sparite**. In Volume prova **Risoluzione volume** 384 e aumenta il budget di quad. Zero sceglie la risoluzione in automatico. Un valore maggiore richiede più tempo e memoria. Controlla il risultato anche sul retro.

Il controllo topologico confronta componenti, caratteristica di Eulero e contorni con la superficie di lavoro riparata. Quando appare **Volume ricostruito**, il riferimento è già il volume. Verifica la variazione delle componenti mostrata nel pannello prima di approvarlo.

## Flusso e asimmetria

Il comando **Retopologia completa** valuta le griglie compatibili e applica il flusso adattivo. Il profilo sceglie i parametri iniziali. Non serve selezionare un motore.

In **Asimmetrica** i due lati restano indipendenti. Se hai già un modificatore Mirror attivo, la geometria valutata ne include l'effetto. In **Densità e flusso** seleziona l'asse locale e sposta **Densità laterale** verso il lato da dettagliare. Per esempio, +0,6 su X favorisce la parte con X positivo rispetto all'origine.

- Per aumentare il dettaglio sul volto, premi **Densità**, dipingi in rosso e torna in Object Mode. Usa **Flessione** nelle pieghe dei gomiti per scoraggiare i poli.
- Per orientare i vertici esistenti, premi **Modifica guide**, seleziona gli spigoli, premi **Segna guida** e torna in Object Mode. Serve almeno un passo di rilassamento. Le guide esercitano un'attrazione. Per controllare una fila precisa usa il disegno manuale.

## Disegnare anelli sulla scultura

![Esempio su una forma organica con patch e retopologia completa](organic.png)

Apri **Retopologia a mano libera** sulla sorgente. Per un occhio scegli **Anelli** e imposta 24 quad per fila. Premi **Disegna sulla scultura**, poi traccia un contorno vicino alla palpebra e un secondo più esterno. **Fascia** collega linee aperte. **Sezioni** usa segmenti trasversali e comprende la parte nascosta del volume.

Il tasto centrale ruota la vista tra i tratti. **Backspace** rimuove l'ultimo tratto, **Invio** genera la patch e **Esc** annulla. Con **File tra tratti** a zero il plugin stima la spaziatura. Per modificare la patch usa **Correggi tratti → Conferma tratti → Genera nuova patch**. Ogni patch rimane separata e richiede il collegamento manuale dei bordi al resto della mesh.

## Verifica prima di animare o esportare

- **RMS e picco** indicano lo scostamento campionato in percentuale della diagonale. Un buon valore medio può nascondere la perdita di una singola parte.
- **Seleziona poli interni** evidenzia i vertici interni con valenza diversa da quattro. Prova pose estreme su spalle, ginocchia e bocca. Il motore automatico non identifica l'anatomia. In Flusso organico controlla anche gli incroci tra facce senza vertici in comune.
- **Rifinitura e output** controlla materiali, UV e pesi. Usa la posa di riposo per i pesi. Scheletro, modificatori e shape key restano sull'originale.
- **Macchie nella texture**. Il trasferimento UV è una stima. Con tante isole UV conviene fare un nuovo unwrap e un bake. Crea una copia del materiale del risultato, una nuova immagine attiva in un nodo Image Texture e usa Cycles con **Selected to Active**. Seleziona prima la sorgente, poi la nuova mesh come attiva. Per il colore usa **Diffuse → Color** con Direct e Indirect disattivati. Regola l'estrusione in base alla scala, controlla il bake e salva o incorpora l'immagine. Per le normali ripeti su un'immagine Non-Color in modalità Normal, spazio tangente. Il bake è un passaggio separato.

## Diagnosi locale da Terminale su macOS

Con il progetto scaricato e il Terminale nella cartella che contiene `tools`, sostituisci il nome di esempio con il tuo file. Questo comando importa il GLB in una sessione temporanea, stampa le statistiche e termina senza salvare il modello.

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --disable-autoexec \
  --python-exit-code 1 -P tools/diagnose.py -- "$HOME/Downloads/modello.glb"
```

`isolated` conta i punti senza facce, `bad_surface_vertices` i vertici di superficie problematici e `bad_edges` gli spigoli irregolari. Molte `components` con `coincident_borders` vero sono un indizio di superficie frammentata. I bordi aperti regolari sono ammessi.
