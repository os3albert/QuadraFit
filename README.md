# QuadraFit • Retopologia per Blender

[**Linea 1.1** · Retopology in un clic, estensione autonoma](LINEA.md)

[QuadraZone 1.4.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadrazone-1.4.2.zip) · [QuadraFit 0.19](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadrafit-0.19.0.zip) · [Guida all’uso](GUIDA.md) · [Demo Blender](downloads/0.3.0) · [Versioni](https://github.com/os3albert/QuadraFit/releases) · [Guida tecnica e test](TESTS.md)

**0.19.0 beta** · Blender 4.3+ · Verificato su Linux con Blender 4.3.2, 5.2.2 LTS e 5.3.1 · GPL-3.0-or-later

Genera quad su un modello intero con **Retopologia completa** oppure disegna dove devono passare gli anelli. La mesh originale rimane nella scena. Il calcolo è locale.

![Scultura a sinistra, 576 quad disegnati al centro, risultato automatico da 910 quad a destra](organic.png)

*La stessa forma in tre lavorazioni. A sinistra la superficie iniziale, al centro sette sezioni guidate unite da 576 quad, a destra il volume chiuso generato automaticamente con 910 quad.*

## Installazione

1. Scarica **quadrafit-0.19.0.zip** dal [pacchetto della versione 0.19.0](downloads/0.19.0). Lascia il file compresso. Gli archivi Source code contengono l'intero progetto e servono allo sviluppo.
2. In Blender apri **Edit → Preferences → Get Extensions**, usa il menu in alto a destra e scegli **Install from Disk**. Seleziona lo ZIP e abilita l'estensione.
3. In **Object Mode** seleziona una mesh, porta il mouse nella vista 3D e premi **N**. Apri **QuadraFit**.

## Novità della versione 0.19

Con **Character**, simmetria X e **Anelli occhi e bocca**, QuadraFit prova a ridurre le svolte brusche delle file sulla mesh finita. Controlla anche il risultato con le pose del viso. I poli e la connettività restano al loro posto.

**QuadraZone** recupera i pannelli interamente densi isolati da bordi protetti. **QuadraClean** e **QuadraTexture** seguono i nodi Reroute anche sulle UV e sul colore di base.

[![Griglia di prova, selezione e nodi](docs/raccordi.png)](GUIDA.md#raccordi-del-viso)

[Uso e limiti](GUIDA.md#raccordi-del-viso) · [Metodo e regressioni](TESTS.md#raccordi-della-versione-019)

## Novità della versione 0.18

Su una mesh con anelli di occhi e bocca, **Crea pose del viso** aggiunge una chiave di forma per ciascuna palpebra e una per il sorriso. Il comando conserva il reticolo e lascia le tre chiavi a zero. Include il controllo delle lunghezze e una prova dei raccordi in posa. **QuadraZone** protegge le pieghe anche quando recuperi le facce interne. **QuadraClean** e **QuadraTexture** seguono il materiale collegato all’uscita attiva.

[![Pose del viso sul manichino sintetico](docs/pose-viso.png)](GUIDA.md#pose-del-viso)

[Guida alle pose](GUIDA.md#pose-del-viso) · [Prove e limiti](TESTS.md#pose-del-viso-e-raccordi)

## Novità della versione 0.17

**Character con simmetria X** rifinisce il naso dopo il recupero dei dettagli sulle sculture ricostruite a volume. Il motore protegge anche i raccordi vicini agli anelli del viso. **QuadraZone** rispetta le pieghe durante la chiusura delle interruzioni. **QuadraClean** e **QuadraTexture** leggono la mappa UV usata dal materiale.

[![Tre prove sintetiche sul profilo, sui bordi e sul colore](docs/profilo-uv.png)](GUIDA.md#profilo-pieghe-e-colore)

[Metodo e prove riproducibili](TESTS.md#controlli-della-versione-017)

## Profilo e articolazioni nella 0.16

**Bipede FK** cerca la punta del naso, aggiunge tre file al collo e adatta il raccordo tra braccio e torace. **Patch e flussi** distingue i singoli circuiti dalle file che li collegano. Per modelli scolpiti con molti frammenti UV, **Ottimale** e **Character** recuperano dettagli dalla superficie originale dopo la ricostruzione volumetrica.

[![Circuiti di viso, collo e spalle sul manichino sintetico](docs/anatomy.png)](GUIDA.md#controllare-il-profilo-e-le-articolazioni)

[Prova sul tuo personaggio](GUIDA.md#controllare-il-profilo-e-le-articolazioni) · [Metodo e riferimenti](ANIMAZIONE.md#profilo-e-articolazioni) · [Controlli della versione 0.16](TESTS.md#profilo-anelli-e-dettagli)

## Patch e flussi

**Patch e flussi** evidenzia prima gli anelli chiusi e i percorsi aperti sugli spigoli della mesh. Premi **Insieme** per vedere come delimitano le patch colorate. [Guida illustrata e legenda](GUIDA.md#patch-e-flussi)

[![Percorsi principali sovrapposti alle patch di una manica piegata](docs/main-both.png)](GUIDA.md#patch-e-flussi)

**Retopologia completa** regola anche la distanza tra vertici lungo ciascuna fila. Sulla manica di prova, con gli stessi sei passi, la deviazione media passa da 1,64° nella versione 0.14 a 1,24° nella 0.15. La rifinitura conserva poli e collegamenti. [Come misuriamo i risultati](TESTS.md#percorsi-principali-e-spaziatura)

## Rifinitura dei flussi

**Retopologia completa** rifinisce le file sulla mesh finale. Il pannello mostra la deviazione media e il 95° percentile. Nella prova della 0.14 la media scende da 3,82° a 1,64° lasciando invariati tutti i collegamenti. [Come leggere il risultato](GUIDA.md#rifinitura-dei-flussi) · [Metodo e fonti](TESTS.md#rifinitura-delle-file)

[![Manica piegata prima e dopo la rifinitura](docs/fairing.png)](GUIDA.md#rifinitura-dei-flussi)

## Anelli del viso

Con **Character → Simmetria X → Anelli occhi e bocca**, **Retopologia completa** raccorda le fasce del viso alla griglia del corpo. Se le verifiche falliscono conserva la griglia iniziale. La funzione è pensata per personaggi interi in verticale, rivolti verso −Y. [Impostazioni e limiti](GUIDA.md#anelli-del-viso) · [Misure e prove in posa](TESTS.md#anelli-e-deformazioni-del-viso--0130)

[![Occhi e labbra sulla griglia di prova a riposo e in posa](docs/face-rings.png)](GUIDA.md#anelli-del-viso)

## Flusso adattivo e selezione

[Flusso adattivo](GUIDA.md#flusso-adattivo) riunisce in un solo comando l’adattamento della griglia, il controllo dei flussi e la verifica dei contatti. Scegli **Character** e poi **Simmetria X** per lavorare su entrambe le metà. QuadraZone 1.4.2 conserva le facce già scelte quando cambi soglia, piega o chiusura. [Come continuare una selezione](GUIDA.md#continuare-una-selezione).

| QuadraFit · un solo comando | QuadraZone · ripresa in Edit Mode |
| --- | --- |
| [![Pannello compatto](docs/adaptive.png)](docs/adaptive.png) | [![Continua selezione](docs/resume.png)](docs/resume.png) |

## Texture, patch e parti aperte

**[QuadraTexture 1.2.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadratexture-1.2.2.zip)** funziona da solo. Le stesse funzioni sono incluse in **[QuadraClean 1.3.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadraclean-1.3.2.zip)**. Conserva il modello originale con UV e immagine. Usa **Voxel + texture su copia** per creare una nuova mesh con il colore riproiettato, oppure **Ripristina texture** sul risultato di un remesh esistente. [Guida alla texture](QUADRACLEAN.md#ripristinare-il-colore-dopo-il-remesh).

QuadraFit offre i profili **Abiti** e **Foglie**. In Object Mode scegli **Patch e flussi**. In Edit Mode seleziona un quad e premi **Flussi del quad attivo**. [Guida illustrata ed errori di QuadriFlow](GUIDA.md#patch-e-flussi).

| Patch della griglia | Due direzioni dal quad bianco |
| --- | --- |
| ![Patch colorate](docs/patches.png) | ![Flussi rosso e azzurro](docs/strips.png) |

## Togliere il reticolo e riunire superfici divise

[Scarica QuadraClean 1.3.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.19.0/downloads/0.19.0/quadraclean-1.3.2.zip) · [Guida alla pulizia dei GLB](QUADRACLEAN.md)

QuadraClean è un’estensione separata. In **N → QuadraClean** prova prima **Vista pulita**. Per correggere le divisioni della mesh crea una copia con **Salda e leviga** oppure usa **Salda e uniforma densità** per ridistribuire anche i punti. Puoi esportare la sola copia in GLB.

## Selezionare una zona e rifare i quad

![Schema del clic su una giacca e dell’aggiunta della manica](docs/zone.svg)

Installa anche **QuadraZone** per isolare un capo con il mouse. In **N → QuadraZone** premi **Mappa densità** e clicca al centro di un pannello. Con **Mantieni selezione** attivo ogni clic aggiunge una zona. **Ctrl + clic** la sottrae. Premi **Invio** per rifinire la selezione in Edit Mode. Con **Estrai e retopologizza** ottieni una copia della zona e un risultato separato a quad. La sorgente rimane nella scena. QuadraZone da solo consente la selezione e l’estrazione.

**[Buchi nella selezione](GUIDA.md#recuperare-i-buchi-nella-selezione)** — Premi **H** durante l’anteprima oppure **Seleziona buchi interni** in Edit Mode. Il comando combinato recupera anche le facce mancanti sulla copia. QuadraFit può chiudere piccoli fori residui prima della retopologia. Per conservare piccole aperture intenzionali scegli **Chiudi piccoli fori → Disattivato**.

In QuadraFit **Densità originale** influenza la distribuzione dei quad. **Simmetria X** risolve il lato positivo e condivide il bordo centrale con la metà riflessa. **Smooth geometrico** aggiunge una suddivisione reversibile sui risultati con pochi quad.

[Guida grafica alla selezione](GUIDA.md#selezionare-abiti-e-superfici-con-quadrazone) · [Densità](GUIDA.md#distribuire-i-quad-in-base-alla-densità) · [Simmetria e smooth](GUIDA.md#simmetria-x-e-smooth)

## Ricostruzione locale da immagine

In **Parti e ricostruzione AI** premi **Individua parti** e scegli la zona da correggere, oppure seleziona direttamente le facce. **Dividi copie** crea fino a 15 pezzi selezionabili su un bipede. Il riconoscimento usa i pesi del rig e le proporzioni della mesh.

Con **Installa TripoSR locale** aggiungi il motore opzionale da circa 436 MB più librerie. Richiede Python 3.11–3.13. Ritaglia la foto della sola zona, scegli **Ricostruisci da immagine**, allinea la nuova superficie e premi **Adatta su copia**. Il cursore **Prima / dopo** conserva il controllo sulla modifica. Il retro è stimato. La copia mantiene la topologia di partenza e non può separare dita fuse o aggiungere articolazioni.

[Guida alla selezione e alle reference](GUIDA.md#ricostruire-una-parte-da-una-foto) · [TripoSR di Tripo AI e Stability AI](https://huggingface.co/stabilityai/TripoSR) · [Esportazione ONNX di fernandotonon](https://huggingface.co/fernandotonon/QtMeshEditor-triposr-onnx)

## Animazione corporea

Seleziona una mesh intera in posa A e usa **Rig automatico → Bipede FK → Retopologia completa**. Il nuovo motore costruisce anelli integrati per occhi, bocca, gomiti, polsi e ginocchia. Aggiunge un rig FK di 16 o 18 ossa, pesi normalizzati e otto shape key correttive. Prova automaticamente otto pose. **Seleziona anelli anatomici** mostra le zone controllate e **Entra in Pose Mode** apre lo scheletro.

Il profilo è studiato per bipedi stilizzati rivolti verso −Y con Z in alto e piedi separati. Crea un guscio unico, con vestiti incorporati e dita lunghe unite. L'animazione facciale, le dita indipendenti e la simulazione degli abiti richiedono lavorazioni aggiuntive. Controlla il render e la deformazione nelle pose che userai.

[Guida al rig](GUIDA.md#animare-un-personaggio-con-bipede-fk) · [Criteri, fonti e prove di deformazione](ANIMAZIONE.md)

## Profili pronti

Scegli **Ottimale** per una prima prova da 6.000 quad, **Character** per un personaggio da 16.000 quad con curvatura, UV e pesi, oppure **Solidi** per 4.000 quad con spigoli vivi e senza ricostruzione volumetrica. Regola il budget dopo aver scelto il profilo e premi **Retopologia completa**. La [guida pratica](GUIDA.md) descrive i comandi e il controllo del risultato.

## Riparazione e asimmetria

La versione 0.5 ripulisce anche i risultati intermedi. I punti isolati lasciati da un motore potevano far comparire “Mesh non manifold” con migliaia di vertici e zero spigoli problematici. Il nuovo messaggio distingue punti isolati, vertici di superficie e spigoli.

**Ricostruzione automatica** riconosce le importazioni molto frammentate con bordi coincidenti e usa un volume di lavoro. **Volume** forza il passaggio. Può chiudere fori e fondere parti vicine. Per abiti separati e superfici aperte intenzionali usa **Disattivata**. Se compare “Volume ricostruito”, il controllo topologico usa il volume come riferimento e il pannello mostra anche la variazione di componenti rispetto alla copia di partenza.

**Ripara mesh sulla copia** è attivo per impostazione predefinita. Con **Retopologia completa** il plugin ripulisce la copia di lavoro, separa gli spigoli con più di due facce e divide le superfici che condividono solo un vertice. Elimina anche le facce duplicate con gli stessi vertici e quelle di area nulla. L'originale resta intatto e i contorni aperti regolari restano ammessi. Il pannello del risultato indica le correzioni eseguite.

La separazione può creare parti indipendenti o nuovi bordi. Il controllo topologico confronta il risultato con la copia riparata. Per individuare i vertici problematici dell'originale seleziona la sorgente e premi **Seleziona difetti**. Il comando entra in Edit Mode sulla mesh di base. Se il problema compare solo dopo i modificatori, la selezione può essere vuota. Se il motore Sezioni non accetta le parti separate, passa ad Automatico.

**Simmetria → Asimmetrica** è l'impostazione iniziale, corrispondente al precedente valore *No*. Segue entrambi i lati della mesh valutata e lascia indipendenti guide e zone dipinte. Un modificatore Mirror già attivo sulla sorgente continua a far parte della geometria valutata.

Per concentrare più vertici su un lato, apri **Densità e flusso**, scegli l'asse locale X, Y o Z e regola **Densità laterale**. Un valore positivo favorisce il lato positivo rispetto all'origine dell'oggetto. Un valore negativo favorisce quello opposto. Zero lascia libera la distribuzione. Per vedere l'effetto prova 6–8 passi di rilassamento su un modello che attraversa il piano scelto. L'influenza è una preferenza del motore e viene ignorata in simmetria X, Y o Z. Se ti serve dettaglio solo in una piccola zona, usa la densità dipinta.

## Modello intero

Premi **Retopologia completa**. Il valore iniziale è 4.000 quad. Il motore automatico valuta la geometria, prova diverse soluzioni e mostra la migliore secondo il punteggio descritto nella [guida tecnica](TESTS.md). Il numero di facce è indicativo.

- **Modelli composti da più oggetti**. Seleziona le parti e abilita **Tutte le mesh selezionate**. Ogni oggetto riceve lo stesso target individuale. Le parti restano separate. Esc interrompe il calcolo conservando i risultati già completati.
- **Confronto**. Con il risultato attivo usa **Alterna reticolo e solido**. L'originale resta abilitato per il render secondo le sue impostazioni iniziali. Le nuove mesh sono escluse dal render finché non usi **Alterna mesh nel render**. Se crei più varianti, controlla anche le icone della camera nell'Outliner.
- **Animazione**. Per una retopologia generica senza il nuovo rig, scegli Character e dipingi le zone di flessione prima del calcolo. Usa **Seleziona poli interni** per controllare i vertici con valenza diversa da quattro. Prova le deformazioni con il rig prima di approvare la mesh.

Il pannello usa un solo flusso di lavoro. Internamente QuadraFit può conservare gli anelli esistenti o costruire una griglia tramite sezioni, accoppiamento di triangoli, QuadriFlow o gabbia. Le griglie passano per lo stesso controllo di qualità. Il rig Bipede FK ha una costruzione anatomica dedicata.

## Disegno sulla scultura

In **Retopologia a mano libera** scegli il tipo di tratto, regola **Quad per fila** e premi **Disegna sulla scultura**. Usa il tasto sinistro per tracciare almeno due linee in sequenza sulla superficie. Le linee arancioni vincolano le file della nuova mesh. Il reticolo azzurro mostra l'anteprima.

| Tratto | Esempio |
| --- | --- |
| Fascia | Traccia due o più linee aperte lungo una guancia o una piega. |
| Anelli | Disegna contorni chiusi, uno dentro l'altro, intorno a un occhio o alla bocca. Il tratto viene chiuso automaticamente. |
| Sezioni | Trascina un segmento trasversale sul braccio, col punto medio sul braccio. Ripeti più avanti. Il piano di taglio segue il segmento e attraversa anche il lato nascosto. |

**Invio** crea una patch separata. **Backspace** rimuove l'ultimo tratto, **Esc** annulla e il pulsante centrale ruota la vista tra i tratti. **File tra tratti** a zero stima la spaziatura. Per un gomito aggiungi tratti vicini sui due lati della piega. Se la superficie cambia rapidamente di direzione, aggiungi un tratto intermedio.

**Correggi tratti** apre le curve salvate in Edit Mode. Sposta i punti, conferma i tratti e scegli **Genera nuova patch**. La versione precedente viene nascosta e resta recuperabile. Se il reticolo si ripiega, le guide restano modificabili. Le patch ricevono UV a griglia e rimangono indipendenti. Unisci i bordi manualmente quando vuoi collegare più patch. Attivare il render di una singola patch esclude la scultura completa.

## Densità, guide e attributi

- **Densità** apre Weight Paint sul gruppo `QF_Density`. Dipingi di rosso per richiamare più vertici. **Flessione** usa `QF_Flex` per aumentare la densità e penalizzare i poli nelle aree che si piegano.
- **Curvatura** aumenta l'influenza nei punti in cui le normali cambiano direzione. L'effetto dipende dalla risoluzione della sorgente.
- **Modifica guide** apre Edit Mode. Seleziona spigoli, premi **Segna guida** e torna in Object Mode. Questi spigoli attraggono i vertici durante il rilassamento. Usa i tratti manuali per imporre file di quad. L'attrazione richiede almeno un passo di rilassamento.
- **Rifinitura e output** permette di trasferire i materiali, la mappa UV attiva e i gruppi di vertici con i rispettivi pesi. Le UV e i pesi sono opzionali. Controlla cuciture, aree sottili e superfici vicine. Il nuovo oggetto fotografa la mesh valutata con i modificatori visibili e la posa corrente. Per trasferire pesi usa la posa di riposo. Il rig, le shape key e lo stack di modificatori della sorgente restano sull'originale. Bipede FK crea rig, pesi e correzioni propri.

![Nodo prima e dopo il remeshing](preview.png)

*Nodo della demo. A sinistra 30.720 triangoli, a destra 1.547 quad. Il reticolo mostra gli spigoli reali.*

## Limiti

Gli anelli guidati seguono i tratti dell'artista. La modalità automatica non riconosce semanticamente muscoli, articolazioni o lineamenti. Esamina occhi, bocca, dita e contatti tra parti. La verifica topologica non esclude tutte le autointersezioni o i difetti locali. La riparazione locale lascia aperti i contorni regolari. La ricostruzione volumetrica può modificare fori, strati interni e piccoli dettagli. Per sculture molto grandi considera la memoria richiesta da un secondo processo Blender. L'anteprima manuale viene calcolata nella vista e può richiedere tempo.

QuadraFit è indipendente da Exoside. Il [manuale pubblico di Quad Remesher](https://exoside.com/quadremesher/quadremesher-doc/) è stato un riferimento per i controlli dell'interfaccia. Non sono stati eseguiti confronti diretti con il prodotto commerciale.

[Licenza](quadrafit/LICENSE) · [Test, metriche e compilazione](TESTS.md)
