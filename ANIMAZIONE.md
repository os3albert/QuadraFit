# Topologia e deformazioni in QuadraFit 0.16

**Bipede FK** è un motore per un personaggio stilizzato che guarda verso −Y, in piedi lungo Z, in posa A. Produce un guscio continuo con anelli, pesi normalizzati e uno scheletro per animazione corporea. Funziona in locale. Leggi la [procedura di utilizzo](GUIDA.md) prima di applicarlo a un personaggio di produzione.

## Profilo e articolazioni

[![Manichino sintetico con gli anelli verificati in Blender](docs/anatomy.png)](GUIDA.md#controllare-il-profilo-e-le-articolazioni)

- [Topology Guides, Modeling with Animation in Mind](https://topologyguides.com/modeling-for-animation) illustra come l’asse di movimento e i poli influenzino una piega. Il nuovo schema FK aggiunge tre anelli completi fra la sommità delle spalle e la mandibola. I sei anelli di supporto del collo devono avere vertici di valenza quattro.
- Le [tavole di Polycount sulle spalle](https://wiki.polycount.com/wiki/ShoulderTopology), in particolare quelle di Brian Tindall e Pior Oberson, mostrano diverse transizioni fra pettorale, deltoide e scapola. Con un profilo riconosciuto e almeno dieci segmenti per quarto di anello, la nuova apertura aumenta di due spigoli in larghezza e ne perde due in altezza. Il perimetro conserva lo stesso numero di spigoli. I poli inferiori cambiano posizione rispetto alla piega ascellare. Il motore ridistribuisce gli angoli troppo compressi nel raccordo e verifica gli anelli su entrambi i lati.
- Nello [schema facciale di Tom Parker su Polycount](https://wiki.polycount.com/wiki/FaceTopology) le zone orbitali e periorali hanno circuiti propri. Il generatore con simmetria X mantiene le fasce concentriche, stima la posizione delle orbite e raccorda il bordo esterno ai contorni interni. Il centro rimane chiuso. Le tavole sono riferimenti di progetto. Le proporzioni e le soglie sono scelte empiriche.

Il comando **Patch e flussi** legge la connettività reale. Sulla nuova mesh FK ogni anello ha un identificatore distinto. L’analisi verifica la continuità del circuito prima di dargli priorità e rispetta materiali, spigoli marcati e cuciture attive. I confini tra regioni colorate possono includere suddivisioni utili alla lettura. In Edit Mode le due fasce del quad attivo seguono invece le facce adiacenti attraverso i lati opposti.

## Criteri studiati

| Problema | Principio | Scelta nel motore |
| --- | --- | --- |
| Una piega cambia bruscamente direzione | Le file di vertici devono attraversare l'articolazione e distribuire la flessione | Anelli trasversali con la stessa connettività prima e dopo gomito e ginocchio. Controllo di cinque anelli centrali per giunto |
| Una fossetta compare sotto suddivisione | I poli possono concentrare la deformazione | Gli anelli controllati accettano solo vertici di valenza quattro. Le diramazioni introducono poli nei raccordi |
| Si perde la forma di palpebre e labbra | Il flusso locale segue i contorni delle aperture | Tre regioni della griglia del volto sono sostituite da file ellittiche concentriche. I centri sono stimati e regolabili. Gli occhi e la bocca restano superfici chiuse |
| Ascella e cavallo si strappano | La transizione tra due cilindri deve condividere i vertici | Il bordo di ogni apertura della spalla diventa il primo anello del braccio. Un arco comune raccorda le due gambe |
| Un polso riceve il peso della coscia vicina | Il trasferimento per distanza può attraversare lo spazio tra superfici | Diffusione dei pesi lungo gli spigoli della nuova mesh, con massimo quattro influenze normalizzate |
| Il modello si schiaccia o si gonfia in posa | Skinning e topologia vanno verificati insieme | Armature con Preserve Volume, correzioni guidate dall'angolo e confronto delle lunghezze degli spigoli dopo la deformazione |

### Riferimenti

- [Polycount, Principles of Topology](https://wiki.polycount.com/wiki/Topology) tratta silhouette, densità, superfici manifold e collocazione dei poli.
- [Polycount, Limb Topology](https://wiki.polycount.com/wiki/Limb_Topology) e [Shoulder Topology](https://wiki.polycount.com/wiki/ShoulderTopology) raccolgono esempi di raccordi e flessioni articolari. Il confronto di RobSanta mostra come la disposizione degli spigoli cambi la piega a densità simile.
- [Polycount, Face Topology](https://wiki.polycount.com/wiki/FaceTopology) include lo schema di Tom Parker su orbite, naso e zona periorale.
- [Ladislav Kavan, Direct Skinning Methods and Deformation Primitives, SIGGRAPH 2014](https://skinning.org/direct-methods.pdf) illustra la perdita di volume nella torsione, i quaternioni duali e il rigonfiamento che può comparire nella flessione.

I riferimenti guidano il progetto. I numeri di anelli, gli angoli e le soglie seguenti sono scelte empiriche di QuadraFit. Le prove non costituiscono uno standard universale di produzione.

## Dalla forma alla griglia

Il motore stima cavallo, estremità delle mani, larghezze e mento dalla silhouette. Costruisce la connettività su una figura parametrica ad altezza normalizzata. La precisione dipende dalle proporzioni. I riferimenti del viso sono stime geometriche. Un volto con occhi molto distanti, asimmetrie marcate o un mento coperto può richiedere regolazioni.

Ogni anello riutilizza i vertici di confine. Alle estremità una griglia quadrata chiude il contorno. L'adattamento alterna regolarizzazione e proiezioni limitate su una BVH della sorgente con controllo della direzione delle normali. Gli incroci rimasti vengono trattati localmente. Il motore scarta i candidati con fori, componenti distinte, quad concavi, intersezioni rilevate, RMS campionato oltre l'1,8% o picco campionato oltre il 12% della diagonale.

Un vestito, una scarpa o un occhio separato diventano parte della stessa superficie esterna. Il volume può perdere dettagli interni. Si può mantenere la sorgente per rifare il bake o per lavorare sulle parti da conservare a parte. Per abiti simulati, dita separate, imboccatura della bocca, denti, lingua o palpebre che si chiudono, occorre una topologia dedicata.

## Rig e correzioni

I pesi iniziali seguono le file della griglia. Una diffusione sul grafo usa una conduttanza inversamente proporzionale alla lunghezza dello spigolo elevata a 1,6. Il motore conserva le quattro influenze più forti e rinormalizza. Lo scheletro ha 16 ossa senza pollici e 18 con i pollici. Usa la cinematica diretta (FK). Il movimento di un osso padre si propaga ai figli.

QuadraFit calcola otto shape key correttive, quattro per lato. Valuta gomito a 65°, ginocchio a 55°, spalla a 40° e flessione combinata del braccio a 60° e 38°. Proietta iterativamente le lunghezze estreme verso il 60–135% della lunghezza iniziale e approssima la correzione locale con le rotazioni pesate delle ossa. Il driver usa la rotazione X locale positiva e limita l'influenza a uno. La correzione combinata segue il minimo delle due attivazioni. I driver sono espressioni matematiche semplici.

## Cosa verifica il pannello

Il plugin duplica temporaneamente il rig e la mesh, ricollega i driver alla copia e legge i vertici valutati da Blender. Rimuove le copie al termine. La posa attiva e i fotogrammi chiave della sorgente rimangono invariati. Il test è pensato per il rig generato. Eventuali modificatori aggiunti dall'utente, vincoli e driver personalizzati richiedono un controllo dedicato.

| Prova | Angoli locali in gradi |
| --- | --- |
| Riposo | Tutte le rotazioni azzerate |
| Gomiti | Entrambi gli avambracci a 65 |
| Ginocchia | Entrambe le gambe inferiori a 55 |
| Spalle | Entrambe le braccia a 40 |
| Anche | Cosce a 25 e ginocchia a 35 |
| Busto | Colonna a 12, torace a 8 e testa a −12 |
| Saluto | Braccio sinistro a 32, avambraccio sinistro a 52 e testa a −5 |
| Passo | Coscia destra a 20, ginocchio destro a 27, avambraccio sinistro a 24 e braccio sinistro a 12 |

Il rapporto `qf_pose_report` registra le coppie di facce intersecate senza vertici in comune, i quad con almeno un angolo non convesso nel piano locale e gli spigoli sotto il 50% o sopra il 150% della lunghezza a riposo. Nel pannello, 60%–140% significa che lo spigolo più compresso mantiene il 60% della lunghezza e quello più allungato raggiunge il 140%.

Le prime flessioni coincidono con gli angoli di calibrazione. Le pose combinate controllano anche interazioni diverse. Un segno di spunta riguarda solo la posa misurata. Non rileva tutti gli incroci tra facce adiacenti, lo scivolamento degli abiti, la perdita di volume, i problemi delle UV o un piede che scivola sul terreno.

## Verifica di produzione

1. Confronta la silhouette con la sorgente di fronte, di lato e sul retro, anche con una suddivisione temporanea. Controlla la posizione delle articolazioni.
2. Ispeziona gli anelli e i poli. Prova le torsioni e le pose estreme della tua azione, incluse le transizioni. Controlla contatti fra cosce, busto e avambracci.
3. Controlla materiali, UV e bake in un render. Il trasferimento UV può attraversare cuciture.
4. Se esporti in un altro programma, verifica il supporto di skinning e shape key. I driver Blender non sono portabili in tutti i formati. Effettua il bake dell'animazione e ricontrolla il risultato nell'applicazione di destinazione.
