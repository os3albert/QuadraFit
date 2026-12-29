# Linea 1.1 · Retopology

[Scarica lo ZIP per Blender](https://raw.githubusercontent.com/os3albert/QuadraFit/linea-v1.1.0/downloads/linea-1.1.0/linea-1.1.0.zip) · [Controlla SHA-256](downloads/linea-1.1.0/SHA256SUMS)

**Estensione autonoma per Blender 4.3 e successivi.** Puoi tenerla insieme a QuadraFit. Funziona in locale con il Python di Blender e non richiede modelli AI, account o download aggiuntivi.

![A sinistra la forma asimmetrica inclinata, a destra il risultato della riflessione della metà positiva. Griglie effettive della stessa forma sintetica, viste di fronte.](docs/linea.png)

## Installazione e uso

1. Apri **Modifica → Preferenze → Add-on → menu in alto a destra → Installa da disco**. Scegli lo ZIP ancora compresso e attiva **Linea**.
2. In modalità Oggetto seleziona la mesh. Linea usa l’oggetto attivo nella forma visibile, inclusi i modificatori valutati e la posa corrente. Parti dalla posa di riposo se intendi creare una base per un rig.
3. Nella vista 3D premi **N → Linea**. Imposta il budget e scegli come trattare i lati. Per partire prova 30.000 quad con un personaggio intero o 4.000 con un oggetto semplice.
4. Premi **Retopology**. Puoi ruotare la vista ed esaminare l’avanzamento. **Esc** annulla il calcolo. Attendi prima di modificare la scena.
5. Con **Reticolo** alterna la griglia e la superficie liscia. Seleziona l’originale dall’Outliner per una seconda prova. **Ctrl Z** o **Cmd Z** annulla l’operazione.

| Pulsante | Cosa succede |
| --- | --- |
| **Libera** | Risolve la superficie intera senza imporre corrispondenze. Adatta a espressioni, capi irregolari e oggetti diversi sui due lati. Le piccole differenze possono attenuarsi. |
| **X, Y, Z** | Costruisce la metà positiva lungo l’asse locale scelto. La riflette rispetto al centro degli ingombri locali e salda la linea centrale. La metà negativa viene sostituita. Un accessorio laterale può spostare il centro. |

**L’originale viene nascosto nella vista e resta attivo nel render.** La nuova mesh parte esclusa dal render. Se vuoi usarla come sostituta, prepara i materiali, attiva la sua icona fotocamera e disattiva quella dell’originale. Linea produce geometria. UV, texture, pesi, shape key e armatura rimangono sull’originale.

## Cosa cambia nella 1.1

![Wireframe di Linea 1.0 e 1.1 sullo stesso pezzo tornito e risultato su una testa sintetica con cavità orbitali chiuse](docs/linea11.png)

La scelta del percorso avviene quando premi **Retopology**. L’interfaccia mantiene i controlli del budget e della simmetria. Se il risultato contiene anelli riconosciuti, **Seleziona anelli** passa in modalità Modifica e seleziona gli spigoli reali. Con **Tab** torni alla vista Oggetto. Il conteggio indica gli anelli verificati alla creazione, non viene ricalcolato dopo modifiche manuali. Gli spigoli sono salvati nell’attributo booleano `linea_loops`.

### Profili torniti

Disponi l’asse di rotazione lungo X, Y o Z locale. Per un pezzo tornito scegli **Libera** per mantenere le diverse forme della base e della sommità. Linea cerca una successione di sezioni circolari complete, esamina gli spigoli di ogni sezione e le strisce di triangoli che le uniscono. Accetta anche profili chiusi ad anello e cilindri aperti. Se trova una tacca laterale, un foro nella fascia, una decorazione asimmetrica o cuciture non saldate può passare al percorso generale. Se scegli di specchiare lungo l’asse di rotazione prevale la simmetria richiesta.

Il [generatore di profili](linea/lathe.py) ricava il meridiano dalla connettività, così può seguire anche una mensola orizzontale o un rientro. Suddivide gli intervalli più lunghi o con maggior distanza dalla corda, usando passi più piccoli a raggio ridotto. Una griglia quadrangolare raccorda le estremità piene. All’interno le file non cambiano fase lungo l’asse. Le file terminali non sono evidenziate. Le soglie di riconoscimento sono strette, una scansione irregolare può richiedere il percorso generale.

### Orbite e labbra

Per una testa isolata o una figura intera usa **Z verso l’alto e viso rivolto a −Y** nelle coordinate locali. Se vuoi seguire le differenze dei lati usa **Libera**. Per ottenere corrispondenze speculari scegli **X**. Parti da 4.200 quad per il test della testa o 30.000 per il corpo intero. Sono punti di partenza, il passaggio richiede una superficie chiusa e almeno 2.000 quad nella griglia iniziale rifinita.

Il [modulo dei contorni](linea/contours.py) verifica due incavi su profili frontali. Per le figure intere usa anche il rilievo del naso e cerca la zona delle labbra. Prova diversi contorni e sostituisce regioni a disco con fasce concentriche e una griglia centrale. Distribuisce gli scarti dei campioni sulle facce vicine per correggere la profondità e attenua la correzione sul raccordo. In Libera i due occhi possono avere conteggi diversi. La testa isolata riceve solo il tentativo sulle orbite.

Ogni anello marcato deve proseguire per spigoli opposti a ogni vertice di valenza quattro. La cornice esterna e i raccordi della griglia centrale sono esclusi. La validazione controlla anche distanze locali, pieghe, contatti fra facce disgiunte e connettività. Se i contorni non superano i controlli, Linea mantiene la griglia valida. Orbite passanti, denti separati e mandibole articolate non vengono ricostruiti come parti anatomiche. I raccordi possono aggiungere poli e deviazioni. Prima del rig verifica chiusura delle palpebre, sorriso e compressione alle commissure.

## Studi e scelte di progetto

- [Jakob e altri, Instant Field-Aligned Meshes](https://igl.ethz.ch/projects/instant-meshes/) e [Huang e altri, QuadriFlow](https://yichaozhou.com/publication/1805quadriflow/paper.pdf), sezioni 3 e 4. Distinguono orientamento, posizione e singolarità. Linea conserva QuadriFlow di Blender sul percorso generale. L’ottimizzazione del campo da sola non garantisce un anello anatomico, perciò la 1.1 modifica la connettività locale.
- [Tavole FaceTopology](https://wiki.polycount.com/wiki/FaceTopology), in particolare [occhio](https://wiki.polycount.com/w/images/c/c5/Topo_larking-eye.jpg) e [bocca](https://wiki.polycount.com/w/images/5/5d/Topo_larking-mouth.jpg), e [strumento Loops di RetopoFlow](https://github.com/CGCookie/retopoflow/blob/master/docs/loops.md). Hanno guidato la distinzione tra strisce di facce, spigoli continui e supporto intorno all’apertura. Le tavole sono esempi artistici e non fissano un numero universale di anelli.
- [Trimesh, funzione revolve](https://github.com/mikedh/trimesh/blob/main/trimesh/creation.py) costruisce una superficie ruotando un profilo fornito. Linea deve prima verificare e recuperare il profilo dalla mesh, poi decide spaziatura e raccordi a quad.
- [Manuale pubblico Quad Remesher, sezione B.3](https://exoside.com/quadremesher/quadremesher-doc/). Il compromesso fra budget e dimensione locale ha guidato i test a diverse risoluzioni. Le soglie sono empiriche. Nessun codice di questi progetti è stato importato e non è stato eseguito un confronto con il prodotto commerciale. Il modulo facciale di QuadraFit è incluso sotto la licenza GPL-3.0-or-later del repository.

## Misure della 1.1

Stesso pezzo sintetico tornito, 1.600 quad richiesti, modalità Libera, Blender 5.2.2 LTS su Linux. Le distanze RMS sono calcolate dai vertici della sorgente alla superficie finale e riportate in milionesimi dell’altezza. La deviazione locale segue coppie di spigoli opposti nel piano tangente.

| Indicatore | 1.0 | 1.1 |
| --- | ---: | ---: |
| Quad ottenuti | 1.433 | 1.600 |
| Poli interni | 12 | 8 |
| Scarto RMS | 1.787 | 660 |
| Deviazione media / 95° percentile | 4,37° / 14,56° | 3,25° / 11,25° |
| Quad con lato maggiore sopra tre volte il minore | 0 | 160 |
| Tempo di una singola esecuzione | 7,59 s | 1,07 s |

La 1.1 privilegia la continuità dei 45 anelli interni e conserva i gradini del profilo. Alcuni quad sono più allungati, con rapporto massimo 3,40. I tempi dipendono dal carico della macchina e il numero effettivo di quad differisce. L’immagine mostra una forma tornita senza taglio e un volume sintetico con incavi chiusi. Non sono i modelli delle schermate di riferimento.

Lo ZIP è stato installato e provato su Blender 4.3.2, 5.2.2 LTS e 5.3.1 per Linux. [Test dei profili](tests/linea_profiles.py) con permutazione degli assi, variante scheggiata, apertura, orbite sintetiche e rifiuto del perimetro di una singola faccia come anello strutturale.

## Come leggere la griglia

Osserva la sagoma di lato e poi segui gli spigoli in modalità Modifica. Nei vertici interni con quattro spigoli, le due direzioni proseguono attraverso i lati opposti del ventaglio di facce. Nei poli questa corrispondenza può interrompersi. Un numero basso di poli da solo non assicura anelli concentrici su labbra e palpebre. Verifica le zone di piega prima del rig. Per collocare anelli a mano puoi usare gli strumenti guidati di [QuadraFit](GUIDA.md).

Se il risultato perde un dettaglio, riparti dalla scultura e aumenta il budget. Se mancano elementi solo da un lato, scegli **Libera**. Se il calcolo si ferma, controlla superfici sovrapposte, componenti minuscole, spigoli condivisi da più di due facce e orientamento delle normali. Gli import molto frammentati possono richiedere una superficie volumetrica di lavoro che può fondere strati vicini o colmare piccoli fori. Per una giacca è preferibile una singola superficie continua con orli ben definiti.

## Percorso generale

- **Griglia di partenza.** Linea usa QuadriFlow di Blender sul modello ripulito oppure su una superficie temporanea per import molto frammentati. Verifica i quad, il numero di componenti, la caratteristica di Eulero e i contorni rispetto alla superficie di lavoro. Riprova fino a tre volte se il budget è lontano o la griglia ha difetti come poli interni a due spigoli. Accetta al massimo il 20% di scarto dal budget.
- **Nuove file.** Sulle superfici chiuse da almeno 4.000 quad richiesti usa una griglia più rada e genera quattro quad per ogni cella con punti condivisi. La connettività iniziale determina ancora i percorsi lunghi. Le aperture regolari seguono il percorso diretto e il rilassamento blocca il bordo della griglia risultante.
- **Flusso.** Il modulo [weave.py](linea/weave.py) ricava le coppie di spigoli opposti dalla connettività, misura il cambio di direzione sul piano tangente e ridistribuisce i vertici in base a curvatura e densità di campionamento. Alterna la regolarizzazione con la proiezione verso l’originale e la correzione degli scarti dalla scultura verso le facce. Il campo di densità è geometrico. La ricerca di orbite e labbra è un passaggio separato.
- **Protezione.** Riduce o annulla gli spostamenti locali che ripiegano i quad o provocano contatti tra facce senza vertici in comune. In simmetria corregge anche i gemelli. Ricontrolla il risultato alla precisione di Blender. Questi controlli non escludono ogni possibile contatto fra facce adiacenti.

Le soglie sono scelte empiriche di Linea. La distribuzione della scultura, la versione di Blender e il calcolo nativo possono cambiare la griglia. Per la suddivisione ho consultato le [maschere Catmull–Clark di OpenSubdiv](https://github.com/PixarAnimationStudios/OpenSubdiv/blob/release/opensubdiv/sdc/catmarkScheme.h). Linea calcola i pesi interni con NumPy e aggiunge limiti locali, accoppiamento speculare e aderenza alla superficie. Nessun codice OpenSubdiv è incluso. Le funzioni di pulizia, ricostruzione e simmetria provengono da questo repository, con licenza GPL-3.0-or-later.

## Prove riproducibili

Usa `make test-linea` con Blender nel PATH. Per provare l’installazione, installa lo ZIP in un profilo pulito e lancia `blender -b --python-exit-code 1 -P tests/linea.py` dalla radice del repository.

- [Prova completa](tests/linea.py) con una sporgenza su un solo lato, scala non uniforme, Libera e tutti e tre gli assi, toro, cilindro aperto e rifiuto della scala nulla. Verifica la corrispondenza delle facce riflesse, l’integrità dell’originale e i contatti.
- [Prova del flusso](tests/linea_flow.py) su una manica sintetica perturbata apposta. In Blender 4.3.2 la deviazione media delle file scende da 13,02° a 0,20° e il 95° percentile da 35,02° a 0,49°. Dopo la suddivisione i 3.072 quad superano le pieghe analitiche di 30°, 60° e 90° senza inversioni o intersezioni rilevate tra facce disgiunte. A 90° il rapporto minimo fra lunghezza in posa e a riposo è 0,813. Il test isola il rilassamento su una griglia regolare e non predice la qualità di un rig facciale.
