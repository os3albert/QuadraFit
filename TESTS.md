# Architettura e prove

## Metodo

Il processo principale salva la geometria valutata, le maschere e gli attributi richiesti in file NumPy temporanei. Un secondo Blender parte in background con preferenze di fabbrica ed esecuzione automatica disattivata. Il motore normalizza la diagonale, compensa la scala degli assi, rimuove elementi degeneri e ricostruisce le normali. Gli oggetti vengono elaborati uno alla volta.

**Sezioni** cerca la direzione di massima varianza dei vertici, ordina gli intervalli dei triangoli sull'asse e avanza per piani paralleli. Ricampiona ogni intersezione per lunghezza d'arco e allinea gli anelli provando direzioni e sfasamenti ciclici. Con 4k vertici per anello e n intervalli, due calotte a griglia quadrata chiudono il volume con 4kn + 2k² quad e otto poli di valenza tre. Il rilassamento riproietta i vertici sulla sorgente. Il motore scarta sezioni multiple, pieghe locali e scostamenti campionati troppo grandi. Un volume ramificato può richiedere più patch.

**QuadriFlow** varia il seed e adatta il target delle iterazioni successive in base al numero di facce ottenuto. Riunisce vertici coincidenti sul piano di simmetria. **Gabbia** semplifica la superficie, accoppia triangoli compatibili e divide i poligoni attorno al centro in quad. In Automatico viene provata quando mancano risultati validi, è cambiata la topologia o lo scostamento dal target è almeno il 25%.

**Tratti manuali** usa raggi dalla vista e un albero BVH della scultura. Le sezioni chiuse si ricavano dal grafo degli spigoli intersecati selezionando il contorno più vicino al punto tracciato. La patch mantiene fisse le file vincolate, allinea i campioni, interpola sulla superficie e rilassa le file libere. La verifica locale rifiuta i quad che invertono l'orientamento rispetto alla sorgente. I tratti sono curve POLY editabili. La patch è una nuova mesh, senza dipendenze dal motore automatico.

## Misure e scelta automatica

La proprietà personalizzata `quadrafit_stats` contiene il confronto in JSON. La voce `best` descrive la mesh vincente alla creazione, `history` riporta i tentativi e gli eventuali errori.

- Il controllo rigoroso verifica il numero di componenti, la caratteristica di Eulero e il numero di contorni. Sono invarianti aggregati. La modalità permissiva aggiunge una penalità e segnala le modifiche.
- Le distanze sono calcolate in entrambe le direzioni su campioni di vertici e centri delle facce, poi divise per la diagonale della sorgente. Il picco è il massimo osservato, senza garanzia sulle zone non campionate.
- Il costo di base somma lo scostamento relativo dal target, il doppio del difetto medio di forma (1 − 16 × area / perimetro²), la frazione di poli interni, 60 × RMS e 5 × picco. I pesi sono euristici.
- Con maschere attive il punteggio include la dispersione delle aree locali pesate per la densità desiderata, i poli nelle zone di flessione e la distanza dalle guide. Il rilassamento può redistribuire i vertici senza cambiare la connettività. Il candidato originale rimane in gara.
- Il trasferimento dei materiali cerca la faccia sorgente più vicina. I pesi usano coordinate baricentriche. Il trasferimento UV stima la mappa tangente al centro del quad e la usa quando il campione più vicino attraversa una discontinuità. Verificare sempre le isole con una texture a scacchiera.

## Esempio di esecuzione

Blender 5.3.1 Linux, ZIP installato in un profilo temporaneo. I valori variano con la piattaforma, la geometria e l'esecuzione di QuadriFlow.

| Modello | Metodo | Target | Quad | Poli interni | RMS / diagonale |
| --- | --- | ---: | ---: | ---: | ---: |
| Icosfera allungata | Sezioni | 500 | 512 | 8 | 0,127% |
| Volume organico sintetico | Sezioni | 900 | 910 | 8 | 0,093% |
| Stesso volume | QuadriFlow con rifinitura | 900 | 353 | 8 | 0,501% |
| Toro con due materiali | QuadriFlow | 1.000 | 1.003 | 18 | 0,112% |
| Griglia aperta | QuadriFlow | 1.000 | 1.024 | 0 | <0,001% |
| Suzanne con Subdivision 2 | Gabbia | 4.000 | 4.339 | 1.512 | 0,039% |

La prova sul volume organico usa lo stesso obiettivo iniziale. I budget effettivi differiscono e il risultato di QuadriFlow varia tra le esecuzioni. Non si può dedurre un rapporto generale di qualità o di velocità. La prova su Suzanne mostra perché una distanza ridotta dal modello non garantisce un flusso adatto al rigging.

Su una griglia da 900 quad, la zona dipinta contiene 97 vertici dopo il rilassamento contro 69 senza controlli. La prova con una cucitura fra due isole UV separate non ha prodotto quad che attraversino entrambe le isole. Sono test sintetici.

## Regressioni della versione 0.4.0

Il test di riparazione usa tre facce incidenti sullo stesso spigolo, superfici unite da un singolo vertice, una faccia duplicata con orientamento opposto, una faccia collineare e due coppie di cubi saldati su uno spigolo o un punto. Verifica gli indici e le coordinate dell'originale e la validità dei quad generati. Entrambe le coppie di cubi tornano a formare due componenti chiuse. La proprietà JSON `repair` registra le correzioni sulla copia di lavoro. La firma topologica usata come riferimento viene calcolata dopo la pulizia.

Per la modalità asimmetrica si allunga una sola metà di un'icosfera. Gli estremi iniziali lungo X sono −1 e 1,6. Su Blender 5.3.1 la mesh risultante raggiunge circa −0,9998 e 1,5989. Il secondo test usa una griglia da 900 quad con X tra −1 e 1, 8 passi e intensità 3. Con densità laterale pari a 0, +1 e −1 i vertici con X superiore a 0,1 sono rispettivamente 434, 492 e 378. Il test richiede che il conteggio cambi nel verso previsto e non impone valori esatti.

## Regressioni della versione 0.5.0

**Pulizia dei candidati**. Prima di calcolare la firma, con riparazione attiva vengono rimossi spigoli senza facce e vertici inutilizzati. Il test aggiunge 18.914 vertici isolati a un cubo, verifica il caso di zero spigoli problematici e richiede che rimangano gli otto vertici del cubo. Il rapporto distingue `repair` sulla sorgente da `best.cleanup` sul candidato.

**Frammentazione**. Con riparazione e ricostruzione automatiche servono almeno 1.024 facce, 512 spigoli di bordo, il 90% dei bordi accoppiabili per coordinate esatte e almeno 64 componenti sulla copia pulita. Il volume usa il remeshing voxel di Blender con 200–320 celle sul lato maggiore in automatico. Vengono scartati i gusci residui fino a 16 vertici se rimane almeno una componente maggiore. La superficie iniziale resta il riferimento per le distanze e i materiali. La firma topologica di confronto passa al volume. Il rapporto `proxy` conserva le due firme. Il test esporta e reimporta un GLB sintetico di 1.280 triangoli separati, verifica il volume chiuso e controlla che la sorgente resti integra.

**Flusso organico**. La semplificazione nativa precede un accoppiamento di triangoli pesato per angoli, proporzioni, normali e valenza. Cammini aumentanti di tre spigoli permettono di rimpiazzare una coppia con due. Ogni poligono produce quad attorno al centro. La griglia viene affinata per livelli con un adattamento locale ai quadrati e una proiezione limitata sulla sorgente. Il metodo usa Blender e NumPy senza invocare QuadriFlow. Un toro asimmetrico controlla l'esecuzione indipendente e la conservazione del foro.

La verifica conta i quad con almeno un angolo non convesso nel piano locale e le coppie di facce intersecate senza vertici in comune, rilevate con BVH. Il costo aumenta di 0,02 per ciascun difetto. Solo su una componente chiusa si tenta di attenuare gli incroci con rilassamento locale, fino a otto passaggi. Due cubi sovrapposti verificano che le componenti distinte restino in posizione. In Automatico, su un volume ricostruito, il motore può terminare la ricerca se Flusso organico rispetta la firma, lo scarto dal target è al massimo del 12%, RMS è inferiore allo 0,8%, il difetto medio di forma è sotto 0,20 e i due conteggi sono nulli. Questi controlli non certificano la deformabilità del modello.

## Regressioni della versione 0.6.0

Il [metodo per bipedi](ANIMAZIONE.md) è indipendente dai risolutori generici. Il test costruisce un manichino da ellissoidi e li unisce con i voxel di Blender. Conserva la sorgente, controlla il guscio, i vertici degli anelli, la normalizzazione dei pesi, le otto correzioni, le distanze in posa e l'assenza di oggetti e mesh di prova residui. Fa ruotare un solo avambraccio e verifica che la mano si sposti, che il driver risponda e che la verifica delle pose lasci intatta la rotazione dell'utente.

Su Blender 4.3.2 e 5.3.1 per Linux, senza pollici e con obiettivo 14.500, il manichino ha prodotto 13.855 quad e 54 poli. Tutte le otto prove hanno rispettato le soglie. Il controllo interattivo su 5.3.1 avvia anche il calcolo modale sul manichino e verifica il passaggio a Pose Mode. Il test copre una famiglia limitata di geometrie. La risoluzione e la versione del remeshing voxel possono cambiare i valori ottenuti.

## Regressioni della versione 0.7.0

Il test offline `tests/ai_parts.py` costruisce un manichino, verifica le 15 regioni sull'attributo intero di faccia `qf_body_part`, modifica l'assegnazione e controlla UV, materiali e corrispondenza tra copie e facce originali. Una superficie sintetica sostituisce il risultato del modello per testare l'adattamento senza scaricare nulla. Il test richiede che la sorgente rimanga integra e che tutti i vertici usati dalle facce esterne, incluso il bordo condiviso, mantengano le coordinate. Verifica anche il rifiuto di indici non validi, pezzi modificati e sorgenti cambiate, oltre al ripristino del render.

Per eseguire la stessa prova con inferenza reale dopo l'installazione locale, usa `blender -b --factory-startup --python-exit-code 1 -P tests/ai_parts.py -- /percorso/testa.png`. Fornisci una testa ritagliata su sfondo trasparente. Il test usa un volume 64³ sulla CPU e richiede una superficie generata con più di 100 facce.

Il motore usa [TripoSR](https://github.com/VAST-AI-Research/TripoSR) di Tripo AI e Stability AI, con [encoder INT8 e decoder ONNX](https://huggingface.co/fernandotonon/QtMeshEditor-triposr-onnx/tree/01b2f1add36601f964a89fd8a3159919ced4aa40) pubblicati da fernandotonon sotto licenza MIT. I pesi sono esterni allo ZIP. Il processo Python separato verifica gli SHA-256 prima dell'inferenza, centra la reference su grigio a 512 × 512 e campiona la densità a blocchi. Marching cubes estrae l'isosuperficie a soglia 25. Il decoder calcola i colori per vertice.

La proiezione su BVH attenua gli spostamenti per distanza dal bordo e li diffonde sul grafo dei vertici coincidenti. Riduce localmente i passi che rovescerebbero triangoli o renderebbero concavi gli angoli dei quad. Il controllo è locale e non esclude compenetrazioni distanti. La verifica del rig FK usa le stesse otto pose della versione 0.6.0.

## QuadraZone 1.0 e QuadraFit 0.8

Le prove complete in background sono state eseguite su Linux con Blender 4.3.2 e 5.3.1. Su Blender 5.2.2 LTS sono stati verificati gli ZIP installati, i test di base, le zone, i clic nella vista 3D e la simmetria. Il numero di quad può variare tra versioni del risolutore.

QuadraZone costruisce il grafo duale delle facce visibili in coordinate scalate. Due facce sono vicine quando condividono uno spigolo con esattamente due incidenti. Le posizioni coincidenti vengono raggruppate su richiesta. Il campo usa la densità logaritmica degli angoli per area, quattro passi di diffusione e una scala tra il 10° e il 95° percentile con ampiezza minima log 2. La soglia, il salto tra facce e l'angolo diedro definiscono barriere. Il controllo delle interruzioni estende le barriere, calcola le componenti rimanenti e ridistribuisce i margini con una propagazione simultanea fino a 128 passi. Cuciture esplicite e materiali abilitati impediscono il passaggio. Una fascia troppo larga può restare fuori dalla selezione.

Il comando combinato usa una copia statica. La saldatura di un GLB può creare spigoli con oltre due facce. In questa modalità la riparazione può chiudere piccoli contorni da 3 a 6 spigoli con perimetro fino all'1,5% della diagonale, solo se toccano gli spigoli difettosi. Controlla il conteggio dei microfori. Flusso organico prova fino a tre semplificazioni e regolarizza localmente gli orli. In presenza di pochi incroci tra quad prova piccoli spostamenti di separazione, tenendo il passaggio con meno difetti. Il confronto topologico usa la superficie già riparata. Bordi aperti e fori intenzionali richiedono un'ispezione visiva.

La simmetria taglia il modello normalizzato sul piano locale, risolve la metà positiva e ricostruisce l'altra metà invertendo l'ordine dei vertici. I vertici centrali sono condivisi. Dopo il rilassamento le coppie si sincronizzano. La correzione degli angoli si conserva solo se riduce i quad concavi senza aumentare gli incroci. Il conteggio BVH esclude le facce con vertici in comune. Il test di una sfera verifica le coordinate, le facce speculari e la chiusura sia all'origine sia su una mesh traslata. Una zona asimmetrica sul lato negativo può andare persa.

Il test `tests/zones.py` verifica barriera di densità, materiali, cuciture, duplicati UV, ritorno all'originale, smooth e simmetria. Su una griglia di 120 × 40 celle con spaziatura variabile, confronta lo spostamento medio a parità di budget. Per il test interattivo esegui `blender --factory-startup --enable-event-simulate -P tests/zone_viewport.py` in una sessione separata. Controlla la riga `QuadraZone viewport passed`. Simula annullamento, mappa, clic, aggiunta, sottrazione, conferma, estrazione, retopologia e ritorno alla sorgente.

## QuadraZone 1.1 e QuadraFit 0.9

Il grafo separa le componenti selezionate da quelle escluse. Una componente esclusa deve avere un vicino selezionato e un passaggio valido per ciascun lato di ciascuna faccia. Se manca un collegamento per bordo aperto, faccia nascosta, spigolo ambiguo o barriera attiva, viene esclusa tutta la componente. Ogni zona candidata viene confrontata con l’area della maggiore componente selezionata adiacente. Sui gusci chiusi il limite di area è un criterio euristico per distinguere dentro e fuori.

La riparazione geometrica precede il calcolo della firma topologica e agisce solo sulla copia di lavoro. Oltre ai microfori da separazione, considera anelli semplici da 3 a 128 spigoli con materiale uniforme. Scarta anelli troppo grandi, ripiegati o con normali incompatibili. La triangolazione di Delaunay vincolata avviene sul piano locale. Un controllo BVH verifica l’interno dei triangoli prima di collegarli al bordo. La verifica lascia un margine minimo per il contatto col bordo, perciò non esclude ogni possibile contatto. Il motore genera poi i quad sulla superficie riparata.

La suite completa è stata eseguita su Blender 4.3.2 per Linux. Il test di regressione `tests/holes.py` è stato verificato anche su 5.2.2 LTS con i due ZIP installati e su 5.3.1. Copre isole, rientranze aperte, UV, materiali, cuciture, facce nascoste, soglie, maniche aperte, ostacoli sul piano di chiusura, recupero automatico e riparazione disattivata. In Blender 5.2.2 la verifica interattiva ha usato H, Backspace, H e Invio e il pulsante in Edit Mode su una griglia con tre zone mancanti e un’apertura collegata al bordo.

## QuadraFit 0.10, QuadraClean 1.1 e QuadraTexture 1.0

`tests/recovery.py` verifica una superficie con firma (1, −5, 1) e un pannello fuori dal piano locale. In caso di errore il processo riapre la geometria di ingresso e riprova sulla parte intera. Il controllo confronta componenti, caratteristica di Eulero e contorni rispetto alla superficie di lavoro riparata. La prova verifica anche una lamina curva, una ghiera e un blocco. Sono esempi geometrici, non un test di tutti i tipi di oggetti.

`tests/atlas.py` verifica la direzione delle file di quad, il ripristino della modalità di modifica, il Voxel Remesh con una texture sintetica nota, il trasferimento a una copia senza UV e il mantenimento della sorgente. La rasterizzazione usa un atlante nuovo. Per ogni pixel coperto, una BVH trova il triangolo sorgente più vicino. Le coordinate baricentriche permettono di leggere le UV dei tre angoli del singolo triangolo. La dilatazione riempie solo il margine esterno. Il trasferimento resta sensibile a superfici ravvicinate e alla risoluzione.

Test mirati su Linux con Blender 4.3.2, 5.2.2 LTS e 5.3.1. Gli ZIP installati e il pannello grafico sono stati verificati con Blender 5.2.2 LTS. Per costruire il plugin autonomo usa `make build`. Vengono inclusi gli stessi moduli atlas.py e surface.py di QuadraClean.

## Regressioni della versione 0.11.0

Confronto con v0.10.0 su Blender 4.3.2 Linux. Le scene sintetiche di `tests/seams.py` isolano quattro difetti. Il conteggio dei flussi nella nuova interfaccia include il quad iniziale.

| Caso | Prima | Adesso |
| --- | --- | --- |
| Ghiera da 48 × 12 quad | 96 e 24 attraversamenti | 48 e 12 quad distinti, entrambi i flussi chiusi |
| Pannello estratto da 16 × 10 quad | 0 cuciture, 0 spigoli netti, 0 guide | 10 cuciture, 10 spigoli netti, 16 guide come sulla sorgente |
| Due quad separati con un solo bordo marcato, in QuadraClean e QuadraZone | Da 8 a 6 vertici | 8 vertici con la protezione attiva, 6 disattivandola |
| Voxel Remesh con Extend e UV sul bordo sinistro | 177.116 pixel con blu indesiderato su 177.116 colorati | 0 su 177.116 |

Il test delle marcature confronta gli estremi degli spigoli anche per una selezione parziale. Per la manica, il test automatico usa una fila di 24 quad con due tagli diametralmente opposti. Misura 12 quad fra i tagli e 24 sull’anello. La [prova grafica](GUIDA.md#cuciture-e-flussi-chiusi) usa 18 file e due tagli più vicini fra loro per mostrare il pannello anteriore da 6 quad.

Il test colore usa un cubo, 48 voxel sul lato lungo e un atlante da 512 × 512. L’immagine di 2 × 2 pixel ha il lato sinistro rosso e il destro blu. Tutte le UV sono (0, 0.5). Si contano i pixel con almeno un canale sopra 0,01 e, fra questi, quelli con blu sopra 0,01. La mediana RGB passa da `[0.502, 0, 0.502]` a `[1, 0, 0]`. È un caso limite costruito per rendere evidente il campionamento dal lato opposto. Su personaggi con strati vicini rimane il rischio di proiettare il colore dalla superficie sbagliata.

Su Linux, suite completa con Blender 4.3.2. In Blender 5.2.2 LTS sono stati validati e installati i quattro ZIP e sono stati provati pannello, flussi, colore con entrambe le estensioni, pulizia, selezione, recupero delle parti aperte e profili per oggetti. Con Blender 5.3.1 sono passati i test di cuciture, atlante, fori e deformazioni del bipede. Queste prove non misurano la deformazione facciale su un personaggio reale.

## Flusso adattivo e selezione cumulativa · 0.12.0

Il comando unificato usa una griglia di partenza e uno stesso ottimizzatore per le varianti automatiche. Conserva le opzioni dei generatori interni per gli script precedenti. Il profilo Bipede FK e i tratti manuali hanno una costruzione dedicata.

- **Griglia**. Una sorgente tutta a quad entro il 5% del target può essere usata direttamente. I vertici interni di valenza quattro definiscono due coppie di spigoli opposti. La deviazione di ciascuna coppia rispetto a una retta si misura nel piano tangente. Il costo aggiunge 0,018 per grado medio, 0,012 per grado medio sui vertici regolari della giunzione e metà della frazione di poli interni sulla giunzione.
- **Densità**. La variazione delle normali viene rapportata alla scala locale e al lato di un quad del budget richiesto. Si combina con la densità della triangolazione e con le maschere. Ogni passo corregge la forma del quad e la dispersione delle aree pesate nei dintorni. Lo spostamento è limitato al 26% dello spigolo incidente più corto durante il rilassamento. La fase di correzione dei contatti è distinta.
- **Simmetria**. La metà positiva guida la forma. Le guide vengono riflesse e per le maschere si usa il massimo fra i due lati. Nel caso di un volume connesso chiuso con un taglio completo, la firma attesa deriva dalla metà scelta. Raddoppiare la superficie lungo contorni circolari raddoppia la sua caratteristica di Eulero. Il rapporto salva la firma precedente in `before_mirror` quando cambia. La verifica riguarda la superficie di lavoro dopo eventuale ricostruzione volumetrica.
- **Controlli**. Le griglie automatiche passano per il controllo degli angoli concavi e delle intersezioni fra facce senza vertici condivisi. Un candidato con difetti residui riceve una penalità di 10 più 0,25 per difetto. Si scarta una rifinitura che aumenta uno dei due conteggi. Zero intersezioni rilevate non esclude compenetrazioni fra facce adiacenti o durante una posa.

### Prove riproducibili

| Prova | Prima | Dopo |
| --- | ---: | ---: |
| Rilievo sintetico simile al dorso del naso, 2.304 quad, vertici entro il raggio 0,23 con curvatura 0 e 1 | 97 | 109 |
| Tubo articolato di 576 quad, deviazione media prima e dopo otto passi | 4,89° | 0,59° |
| QuadraZone, facce selezionate prima e dopo aver cambiato i parametri e ripreso con clic semplice | 260 | 520 |

Le prime due righe confrontano configurazioni e passaggi della stessa versione. `tests/adaptive.py` verifica anche corrispondenza delle facce riflesse, bordi, annullamento, sostituzione e facce nascoste. `tests/zone_viewport.py` simula i clic, la conferma, il cambio di impostazioni e la ripresa. Eseguirlo con `blender --factory-startup --enable-event-simulate -P tests/zone_viewport.py` in una sessione di prova dedicata.

Suite completa su Blender 4.3.2 Linux. ZIP validati e installati in Blender 5.2.2 LTS con prove del pannello, selezione, densità, simmetria, maschere, trasferimento, parti aperte e cuciture. Test adattivi e di zona anche in Blender 5.3.1 Linux. Le forme sintetiche non rappresentano un controllo di rig facciale.

## Anelli e deformazioni del viso · 0.13.0

Il profilo Character con simmetria X stima la posizione della testa e del naso, cerca tre dischi e regolarizza il loro perimetro in base alla valenza prevista. Sostituisce ciascun disco con fasce concentriche e una griglia centrale. La bocca viene adattata anche in profondità. La fase precede il trasferimento di UV e pesi. L’attributo intero per faccia `qf_face_rings` distingue le due orbite e la bocca. L’ultima etichetta di ciascuna regione identifica il centro.

`tests/facial.py` costruisce un personaggio sintetico, sceglie 10.000 quad, simmetria X e un tentativo. Risultato dello ZIP installato in Blender 5.2.2 LTS Linux con 10.150 quad, 120 poli interni, tre fasce per occhio e tre intorno alla bocca. Errori RMS locali in percentuale della diagonale della sorgente, prima e dopo l’inserimento delle fasce sulla stessa griglia.

| Campioni della scultura | Griglia iniziale | Con anelli |
| --- | ---: | ---: |
| Occhio sul lato +X | 0,02822% | 0,01748% |
| Labbra | 0,07822% | 0,02421% |
| Parte sporgente del naso | 0,11830% | 0,02350% |

Il confronto usa gli stessi vertici sorgente per entrambe le distanze alla superficie. Sul naso si escludono i punti più profondi per limitare la sovrapposizione con la bocca. Le regioni dipendono dalle proporzioni stimate. La misura valuta l’aderenza locale, senza certificare la posizione anatomica dei loop. La tolleranza sul peggioramento locale è lo 0,001% della diagonale. La griglia precedente rimane disponibile se la nuova supera il limite, perde la simmetria, cambia topologia, presenta pieghe o incroci oppure aggiunge oltre l’8% di facce.

Il test percorre ogni fascia attraverso lati opposti, controlla il riflesso di ogni faccia e verifica i colori sull’anteprima temporanea. Su una sfera verifica il ritorno alla griglia di base. Per ciascun occhio simula una chiusura parziale e per la bocca un sollevamento degli angoli, a metà e a piena intensità. In sei prove nessuna piega o intersezione tra facce prive di vertici comuni. L’area orientata proiettata sulle normali di partenza resta sopra il 50% nei quad coinvolti in questa esecuzione. La soglia di regressione è il 25%. La prova non include un rig né una chiusura completa delle palpebre.

Suite completa su Blender 4.3.2 Linux. ZIP validati e installati su Blender 5.2.2 LTS con prove del viso, flusso adattivo, selezione, colore dopo Voxel Remesh, cuciture e parti aperte. Test del viso sullo ZIP anche in Blender 5.3.1 Linux.

## Rifinitura delle file

### Versione 0.14.0

Due letture hanno orientato il lavoro.

- [Jakob e altri, Instant Field-Aligned Meshes, 2015](https://rgl.epfl.ch/publications/Jakob2015Instant). Il lavoro ottimizza orientamento e posizione in campi locali. Qui le direzioni derivano da spigoli già collegati. Non vengono estratti campi globali né cambiati i poli.
- [libigl, Biharmonic Surfaces e Biharmonic Deformation Fields](https://libigl.github.io/tutorial/#biharmonic-surfaces). La trattazione illustra la perdita di dettagli quando si regolarizza direttamente la superficie. QuadraFit limita gli spostamenti rispetto alla posizione di riposo e blocca i vertici vincolati. Il calcolo è un’iterazione locale originale, senza risolutore biarmonico o codice di terzi incorporato.

Per ciascuna delle due file che attraversano un vertice interno di valenza quattro si proiettano le direzioni uscenti sul piano tangente. La deviazione è l’angolo tra la prima direzione invertita e la seconda. La somma dei versori si annulla quando gli spigoli sono allineati anche se hanno lunghezze diverse. La correzione coinvolge il centro e i due vicini, con un richiamo verso la posizione iniziale. Si eseguono al massimo sei passi sulla sola griglia vincente. Il movimento è limitato al 20% dello spigolo incidente più corto. Le coppie speculari sono aggiornate insieme.

I controlli locali bloccano i vertici dei quad che perdono troppa area proiettata o comprimono gli angoli. Dopo il controllo di pieghe e intersezioni si accetta il risultato solo se migliora la media e non aumenta il 95° percentile. Si controllano anche la giunzione, la forma dei quad, l’errore di densità, le distanze dalla scultura e, quando presenti, i campioni del viso. Per la distanza RMS globale il limite è il valore precedente moltiplicato per 1,005 più 0,000003 della diagonale. Le soglie sono scelte di progetto. Non esiste un singolo valore che garantisca una deformazione professionale.

### Prova di flessione

`tests/fairing.py` isola la fase finale su una manica aperta con 20 vertici per anello, 28 intervalli e una perturbazione periodica. A parità di vertici e collegamenti, con Blender 5.2.2 LTS Linux si ottengono queste misure in posizione di riposo.

| Misura | Prima | Dopo |
| --- | ---: | ---: |
| Deviazione media | 3,82° | 1,64° |
| 95° percentile | 14,34° | 5,66° |
| Media sulla giunzione X | 5,95° | 2,53° |

La prova ripete il calcolo senza simmetria e con X, Y e Z. Verifica i vertici bloccati, i contorni e le coppie riflesse. Applica poi una piega analitica a 30°, 60° e 90° prima e dopo la rifinitura. Nessun quad concavo e nessuna intersezione rilevata tra facce prive di vertici comuni. A 90° dopo la rifinitura il volume resta al 99,85% del riposo e il rapporto minimo di area è circa il 55%. Le chiusure alle estremità sono temporanee per il test. La prova non simula un’articolazione anatomica con pesi di skinning.

`tests/facial.py` controlla la media e il percentile anche sulla griglia finale con anelli, prima delle sei deformazioni del viso. Test mirati in Blender 4.3.2, 5.2.2 LTS e 5.3.1 su Linux.

## Percorsi principali e spaziatura

### Versione 0.15.0

Il confronto usa la stessa manica di 560 quad, la stessa perturbazione, simmetria X e sei passi in Blender 5.2.2 LTS su Linux. Le due colonne riportano i valori **dopo** la rifinitura nelle rispettive versioni.

| Misura a riposo | 0.14.0 | 0.15.0 |
| --- | ---: | ---: |
| Deviazione media | 1,64° | 1,24° |
| 95° percentile | 5,66° | 4,34° |
| Media sulla giunzione X | 2,53° | 1,92° |

Per ciascuna delle due direzioni in un vertice interno regolare, lo scarto di spaziatura è `abs(a-b)/(a+b)`, dove a e b sono le lunghezze degli spigoli opposti. Nella 0.15 la media passa dal 3,77% **in ingresso** all’1,60% in uscita. A 90° il volume è il 99,855% di quello a riposo e l’area relativa minima è il 55,22%. Questa prova isola la geometria di una piega sintetica.

Il motore limita gli spostamenti tangenziali e distribuisce le correzioni sulle file vicine. In produzione usa al massimo sette passi. Ammette per lo scarto un aumento massimo di 0,1 punti percentuali sulla media e 0,3 sul 95° percentile. Restano attivi i controlli sulla forma, sulle intersezioni e sulla distanza dalla scultura. Se il primo tentativo fallisce, riprova con il 65% dello spostamento. Se entrambi falliscono conserva la griglia iniziale.

`tests/paths.py` verifica percorsi e patch su griglia, toro e manica, le cuciture, la variazione del passo, il cambio di vista e la conservazione della mesh originale. La selezione privilegia anelli chiusi e percorsi regolari e distanzia le file parallele. I tag del viso identificano gli anelli che circondano occhi e bocca. Una regione ampia può essere suddivisa ulteriormente per mantenere leggibili i colori. [Tre viste della stessa manica](GUIDA.md#patch-e-flussi)

Le 17 prove di `make test` sono state eseguite in Blender 4.3.2. Prove mirate di percorsi, flessione e viso in Blender 5.2.2 LTS e 5.3.1 su Linux.

## Profilo, anelli e dettagli

### Versione 0.16.0

Le prove pubbliche usano solo geometria procedurale. [Principi e fonti](ANIMAZIONE.md#profilo-e-articolazioni)

| Prova | Verifica |
| --- | --- |
| `tests/biped.py` | Due manichini, uno con una sporgenza nasale sintetica. Per ciascun circuito due soli vicini con la stessa etichetta. Sei anelli al collo e quattro per spalla. Otto pose verificate con armatura e correttivi. |
| `tests/detail.py` | Proiezione su un rilievo, vertici vincolati fermi, ripristino locale dopo concavità o contatto, riconoscimento di un’orbita sintetica e regolazione manuale. |
| `tests/facial.py` | Simmetria faccia per faccia, chiusura dei circuiti, verifica di due intensità per ciascuna palpebra e per il sorriso, ripiego su figura incompatibile. |
| `tests/paths.py` | Percorsi reali distinti da regioni e fasce, tagli alle cuciture, cambio di vista e conservazione dell’originale. |

In Blender 5.2.2 LTS su Linux, la norma degli scarti sulla griglia sintetica di `tests/detail.py` passa da 0,06606 a 0,01035 nelle unità della scena. La prova confronta la griglia iniziale con quella adattata, a vertici corrispondenti. Sul secondo manichino la punta della sorgente ha Y pari a −0,30498 e il risultato FK ha Y pari a −0,30677. Il test richiede uno scarto inferiore a 0,01.

Il recupero dei dettagli usa tre passi lungo le normali. Combina la proiezione dei vertici sulla sorgente con i residui dei punti della scultura distribuiti sui triangoli della griglia tramite coordinate baricentriche. Il limite di spostamento è il 36% dello spigolo adiacente più corto. Si ripristinano localmente le zone che si ripiegano o si intersecano. Sul percorso automatico dopo il volume si prova anche metà o un quarto dello spostamento. Si conserva la variante solo se migliora la distanza RMS campionata e rispetta i limiti di picco, forma e deviazione delle file. Un errore medio basso può nascondere un difetto locale. Controllare sempre profilo, orecchie e raccordi in posa.

## Controlli della versione 0.17

### Raccordo del naso

Fonte primaria consultata prima dell’implementazione, O. Sorkine e M. Alexa, [As-Rigid-As-Possible Surface Modeling](https://igl.ethz.ch/projects/ARAP/arap_web.pdf), SGP 2007, sezioni 2 e 3. La rotazione locale si stima con una decomposizione ai valori singolari e una correzione del determinante. L’articolo alterna stime locali e una soluzione globale con pesi cotangenti. Qui si usano pesi uniformi e sei passi locali smorzati, insieme a residui baricentrici, regolarizzazione tangenziale delle file e redistribuzione secondo area e densità. Implementazione originale GPL-3.0-or-later, senza codice importato.

Il passaggio richiede un guscio chiuso ricostruito dal motore automatico, simmetria X, anelli accettati e recupero dei dettagli riuscito. Si opera entro il 40% della larghezza stimata del viso dalla punta, in proiezione frontale. Massimo 4.096 quad locali e spostamento massimo del 26% dello spigolo incidente più corto. Valori sperimentali del progetto. Nessuna modifica della connettività. La stima del profilo frontale può fallire con occlusioni o pose estreme.

Le facce campionate per occhi e bocca restano ferme insieme alle fasce etichettate. Il controllo avviene sulla mesh completa. Se fallisce il calcolo o peggiorano aderenza, picco, forma media dei quad, errore di area ponderata, deviazione media o P95 delle file, deviazione sul piano o spaziatura media, si salva la griglia già accettata. Si controllano anche ripiegamenti e intersezioni. La chiave `best.profile` nelle statistiche compare solo quando il passaggio riduce l’errore sul naso. Le distanze interne sono in unità normalizzate. Il controllo geometrico a riposo non certifica una posa o uno skinning.

In prova, agire solo sui punti liberi fra gli anelli poteva spostare la superficie immediatamente adiacente alle orbite. Anche proteggendo le orbite, omettere la densità locale poteva peggiorare la distribuzione delle aree. Le due varianti sono state scartate.

### Regressioni riproducibili

Suite completa con Blender 4.3.2 su Linux. Con gli ZIP installati in Blender 5.2.2 LTS e 5.3.1 sono stati eseguiti `detail`, `seams`, `atlas`, `facial`, `biped`, `paths`, `zones` e `recovery`. Per ripeterli con le estensioni abilitate usa il profilo di installazione e ometti `--factory-startup`.

| Caso sintetico | Verifica |
| --- | --- |
| Rilievo gaussiano su griglia, `tests/detail.py` | Il residuo della norma delle distanze fra vertici corrispondenti passa dal 100% della griglia piana al 23,1% dopo il solo adattamento locale. Prova aggiuntiva con densità variabile e verifica dei vincoli di simmetria, spostamento e immobilità degli anelli. |
| Risvolto a 90°, `tests/seams.py` | Con soglia di piega a 35° e margine 3 si selezionano 10 facce invece di 12. Dal lato corto se ne selezionano 2. Con filtro angolare spento si ottengono tutte e 12. |
| Due UV, `tests/seams.py` | Su un cubo con atlante 128 × 128 e immagine a due colori, la versione precedente leggeva il rosso dell’editor. Ora legge il verde del render. Si controllano anche due materiali con la stessa immagine, una UV esplicita e un nome mancante. Il conteggio della figura include il margine di colore. |
| Voxel Remesh con UV diverse, `tests/seams.py` | Su Blender 4.3.2, 48 voxel e 512 px, QuadraClean 1.2 legge 177.116 pixel blu sulla mappa di lavoro. La 1.3 legge tutti i 177.116 pixel rossi previsti sulla mappa di render. Il test verifica anche l’operatore autonomo quando installato. |
| Altre forme, `tests/recovery.py` | Al pannello aperto, alla foglia, alla lunetta e al blocco si aggiunge un manico sagomato. Si confrontano componenti, caratteristica di Eulero e bordi, e si richiedono solo quad. |

La prova successiva riguarda le pieghe alari del naso in un sorriso asimmetrico e il contatto delle palpebre con bulbi separati su un rig facciale. La prova sintetica in `tests/facial.py` include una chiusura parziale e il sollevamento degli angoli della bocca.

## Pose del viso e raccordi

### Versione 0.18.0

**Crea pose del viso** lavora sulla griglia quad finita, in coordinate locali. Si attiva solo su una mesh modificabile, indipendente, senza chiavi e con l’attributo intero di faccia `qf_face_rings`. Il comando prepara prima i dati in memoria. Se una posa viene rifiutata, la mesh resta senza nuove chiavi. I tre cursori partono esplicitamente a zero, anche sulle versioni di Blender che inizializzano le nuove chiavi a uno.

**Fonti e metodo.** Il [controllo sperimentale precedente](https://github.com/os3albert/QuadraFit/blob/139d5ea4bd89ab8261c04a2a1129e63f0a94cf55/docs/prova-deformazione.md) ha isolato la compressione indotta dalla posa su un reticolo regolare. Nel [sorgente di PositionBasedDynamics](https://github.com/InteractiveComputerGraphics/PositionBasedDynamics/blob/master/PositionBasedDynamics/PositionBasedDynamics.cpp), la funzione `solve_DistanceConstraint` ripartisce fra due estremi, secondo la massa inversa, la correzione della distanza rispetto al riposo. [Licenza MIT del progetto](https://github.com/InteractiveComputerGraphics/PositionBasedDynamics/blob/master/LICENSE). Il codice di QuadraFit è originale, GPL-3.0-or-later, senza codice esterno importato.

Qui il movimento è solo lungo Z. Si lascia libero un intervallo di lunghezze. La distanza sul piano XY è fissa, quindi si calcola l’intervallo ammissibile della differenza di quota su ogni spigolo. Venti iterazioni al massimo distribuiscono lo scarto fra gli estremi liberi. Il raccordo diffonde il movimento su tre file di vicini lungo la connettività, con le altre regioni etichettate ferme. Si conserva il segno della differenza di quota quando un’inversione provocherebbe un collasso. Il bersaglio locale è 54–140% della lunghezza iniziale, con una verifica finale al 50–150%. Sono criteri sperimentali del progetto.

**Controlli.** Si calcolano i limiti degli spigoli mossi per tutte le combinazioni dei tre cursori fra 0 e 1. Per ogni spigolo si sommano separatamente i contributi negativi e positivi dei tre spostamenti relativi fra estremi. Il tratto di quota più vicino a zero dà la lunghezza minima. Si controllano anche le sette combinazioni non vuote a metà e fine corsa per concavità, area proiettata e intersezioni fra facce mosse e resto della superficie senza vertici condivisi. Questi 14 campioni non garantiscono assenza di collisioni a ogni istante. Rig, modificatori, occhi separati, mandibola e altre mesh esterne non entrano nel controllo.

### Risultati riproducibili

In `tests/expressions.py`, a parità di posa richiesta e griglia 24 × 24, gli spigoli oltre soglia sono i seguenti.

| Prova sintetica | Maschera netta della 0.17 | Solo raccordo | Raccordo e vincoli |
| --- | ---: | ---: | ---: |
| Palpebra parziale | 16 | 6 | 0 |
| Sorriso | 10 | 0 | 0 |

Si ripete la prova su 12, 24, 36 e 48 quad per lato a metà e fine corsa. Si richiede almeno il 90% dell’escursione massima iniziale. La 0.17 aveva una posa di stress nei test, senza questo operatore. Una prova distinta verifica il rifiuto di uno spigolo che passa per una lunghezza nulla tra due pose con lunghezze finali valide. Le etichette incomplete non devono lasciare neppure la chiave di base.

In `tests/facial.py` rimane la prova originale. Sul manichino finito si aggiungono le tre chiavi, si controllano simmetria e riposo e si misura la mesh valutata da Blender con le tre chiavi attive. In Blender 5.2.2 e 5.3.1 gli spigoli della posa combinata sono fra il 54,0% e il 123,4% della lunghezza di riposo. È una chiusura parziale. Non è una verifica della capacità di chiudere il contorno su una sfera oculare.

In `tests/seams.py` la faccia stretta della scatola di controllo restava inclusa dal recupero dei buchi anche oltre una piega di 90°. Ora a 35° restano selezionate cinque facce e a 180° si selezionano tutte e sei. Su un materiale con due Principled e un Reroute, in Blender 4.3.2, i 5.440 pixel colorati dell’atlante 128 × 128 passano dal verde del nodo scollegato al rosso del ramo attivo. Il controllo del Voxel Remesh con UV diverse resta separato.

**Limiti e prossima prova.** Il raccordo può aumentare la deviazione angolare in posa anche quando riduce gli allungamenti estremi. Il reticolo, la posizione dei poli e le discontinuità a riposo restano invariati. Il prossimo controllo riguarda il cambio di direzione delle file vicino alle commissure e la chiusura asimmetrica su un rig con bulbi oculari. Verificare i contatti prima del trasferimento dei pesi.

## Raccordi della versione 0.19

### Metodo e ipotesi

Nel [sorgente di Polygon Mesh Processing](https://github.com/pmp-library/pmp-library/blob/main/src/pmp/algorithms/remeshing.cpp#L920-L1033) la funzione `tangential_smoothing` proietta il movimento nel piano tangente per i vertici liberi, tratta separatamente le linee caratteristiche e rispetta i blocchi. Licenza MIT. Implementazione originale GPL-3.0-or-later in QuadraFit, senza codice importato.

L’ipotesi è che una piccola correzione della direzione delle due file opposte riduca le deviazioni residue dopo il raccordo degli anelli. Invece del baricentro, `junctions.proposal` usa per ogni coppia di spigoli opposti la somma delle direzioni tangenti unitarie, pesata con il lato più corto, più un termine di riequilibrio dei passi. Le due metà condividono lo spostamento riflesso. Restano fermi bordi, poli e cambi di materiale rilevati sulla griglia. Il passaggio lascia invariati indici e anelli. Può attenuare uno zigzag, ma non può deviare un percorso attorno a un polo.

Il motore prova in ordine 0,045, 0,030 e 0,015 dalla stessa base. Una proposta deve ridurre la somma delle medie e dei P95 angolari senza peggiorare una singola regione oltre la tolleranza numerica. Il controllo usa le due direzioni a valenza quattro in ciascuna fascia. Si confrontano anche RMS e picco delle distanze dalla sorgente sui due occhi separati, sulla bocca e sul naso, oltre a forma, deviazione globale, pieghe, picco globale e intersezioni. Per l’RMS globale campionato è tollerato un aumento relativo dello 0,1%. La verifica delle tre pose precede la sostituzione atomica della griglia. Un rifiuto conserva il risultato precedente. I limiti sono scelte sperimentali. La voce `best.junctions` in `quadrafit_stats` identifica una correzione accettata.

### Risultati sintetici

In `tests/junctions.py` la stessa griglia artificiale da 240 quad viene misurata con il passaggio spento e acceso. Il test isola il calcolo del movimento senza la fase di accettazione su una scultura. Verifica la simmetria X, un blocco unilaterale esteso al partner, il bordo, le zone esterne e il rifiuto delle fasce mancanti.

| Fascia | Media prima | Dopo | P95 prima | Dopo |
| --- | ---: | ---: | ---: | ---: |
| Laterale, ciascun lato | 23,749° | 18,987° | 47,499° | 40,023° |
| Centrale | 23,749° | 18,737° | 47,499° | 37,474° |

Il test `facial.py` controlla separatamente anelli reali sulla mesh del manichino, simmetria delle facce, pose, anteprima e conservazione della griglia su una sfera. Non richiede l’accettazione della correzione su ogni forma. `biped.py` copre otto pose su un bipede sintetico. Restano da verificare le chiusure complete contro occhi separati e il riposizionamento dei poli negli angoli della bocca su rig di produzione.

- `zones.py` riproduce un pannello denso delimitato da materiale. Prima il clic era rifiutato. Ora recupera 36 facce su 36 senza uscire dal pannello, con margini 0 e 3. La partizione aggiuntiva ha un costo sui grafi con barriere di densità.
- `seams.py` inserisce due Reroute in serie su ciascun percorso provato. Prima la sorgente veniva rifiutata. Ora tutti i 16.384 pixel coincidono con il controllo diretto sia per Vector sia per Base Color. Il collegamento Alpha è rifiutato. `atlas.py` prova anche il recupero separato e integrato.

Su Linux, con i quattro ZIP installati in profili vuoti, sono passati i 20 script del target test su Blender 5.2.2 LTS. Su 4.3.2 e 5.3.1 sono passati gli otto script junctions, seams, zones, atlas, facial, expressions, fairing e biped. Per provare le estensioni installate avvia Blender senza `--factory-startup`.

## Riproduzione

Con Blender nel PATH, dalla radice del progetto esegui `make build`, `make test` e `make demo`. Per scegliere un eseguibile imposta `BLENDER=/percorso/blender`. Comandi equivalenti per compilazione e test di base

```sh
mkdir -p dist
blender -b --command extension build --source-dir quadrafit --output-dir dist
blender -b --command extension validate dist/quadrafit-0.19.0.zip
blender -b --command extension build --source-dir quadrazone --output-dir dist
blender -b --command extension validate dist/quadrazone-1.4.2.zip
blender -b --factory-startup --python-exit-code 1 -P tests/smoke.py
blender -b --factory-startup --python-exit-code 1 -P tests/advanced.py
blender -b --factory-startup --python-exit-code 1 -P tests/repair.py
blender -b --factory-startup --python-exit-code 1 -P tests/fragmented.py
blender -b --factory-startup --python-exit-code 1 -P tests/biped.py
blender -b --factory-startup --python-exit-code 1 -P tests/ai_parts.py
blender -b --factory-startup --python-exit-code 1 -P tests/zones.py
blender -b --factory-startup --python-exit-code 1 -P tests/atlas.py
blender -b --factory-startup --python-exit-code 1 -P tests/seams.py
blender -b --factory-startup --python-exit-code 1 -P tests/adaptive.py
blender -b --factory-startup --python-exit-code 1 -P tests/facial.py
blender -b --factory-startup --python-exit-code 1 -P tests/expressions.py
blender -b --factory-startup --python-exit-code 1 -P tests/junctions.py
blender -b --factory-startup --python-exit-code 1 -P tests/detail.py
blender -b --factory-startup --python-exit-code 1 -P tests/fairing.py
blender -b --factory-startup --python-exit-code 1 -P tests/paths.py
blender -b --factory-startup --python-exit-code 1 -P tests/recovery.py
blender -b --factory-startup --python-exit-code 1 -P tests/holes.py
blender -b --factory-startup --python-exit-code 1 -P tests/organic.py
```

Con la riparazione disabilitata il test di rifiuto della mesh non manifold produce intenzionalmente un messaggio di errore. Verifica le righe finali di successo e il codice di uscita. I test includono materiali, scala non uniforme, simmetria X, modificatori, maschere, guide, cancellazione del processo, pesi, UV, elaborazione multipla, patch, poli, modifica delle curve e orientamento.

Per simulare il disegno su una finestra separata esegui `blender --factory-startup --enable-event-simulate -P tests/viewport.py`. Il processo termina automaticamente. Controlla la riga `Viewport tests passed`. Il test disegna due tratti sul cubo, verifica 24 quad e avvia l'operatore automatico nella vista. Su Linux senza monitor si può usare Xvfb.

La demo con il nodo si genera con `blender -b --factory-startup -P tests/demo.py`. La demo organica si ottiene con `blender -b --factory-startup -P tests/organic.py -- --demo`. Per renderizzare gli spigoli usa `blender -b dist/QuadraFit-organico.blend -P tests/preview.py`.

## QuadraClean

Esegui `blender -b --factory-startup --python-exit-code 1 -P tests/clean.py`. Verificato su Linux con Blender 4.3.2, 5.2.2 LTS e 5.3.1. Il test copre una cucitura che termina su un bordo aperto, UV distinte, cambi di materiale, spigoli netti, contatti puntuali, superfici ravvicinate, pieghe, sovrapposizioni ambigue e una griglia irregolare a scala non uniforme. Controlla anche il ritorno alla sorgente, l’esportazione del solo risultato e il ripristino della selezione.

La metrica di disuniformità è la media dei coefficienti di variazione delle lunghezze degli spigoli incidenti, sui vertici con almeno tre vicini. Il confronto avviene sulla mesh già saldata. La redistribuzione limita le variazioni di area proiettata rispetto ai triangoli iniziali e cerca punti vicini sulla superficie iniziale con una BVH. Se la metrica non migliora, mantiene le posizioni della copia saldata. Il controllo locale non esclude tutte le possibili autointersezioni.

Per il controllo visivo attiva **Overlays → Wireframe** e verifica **Vista pulita → Ripristina vista**. Per distinguere geometria e visualizzazione, confronta anche le due versioni con il reticolo attivo alla stessa scala. La [guida a QuadraClean](QUADRACLEAN.md) descrive i limiti del passaggio GLB.
