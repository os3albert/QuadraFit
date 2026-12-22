# QuadraFit • Retopologia per Blender

[QuadraZone 1.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.11.0/downloads/0.11.0/quadrazone-1.2.0.zip) · [QuadraFit 0.11](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.11.0/downloads/0.11.0/quadrafit-0.11.0.zip) · [Guida all’uso](GUIDA.md) · [Demo Blender](downloads/0.3.0) · [Versioni](https://github.com/os3albert/QuadraFit/releases) · [Guida tecnica e test](TESTS.md)

**0.11.0 beta** · Blender 4.3+ · Verificato su Linux con Blender 4.3.2, 5.2.2 LTS e 5.3.1 · GPL-3.0-or-later

Genera quad su un modello intero con **Retopologia completa** oppure disegna dove devono passare gli anelli. La mesh originale rimane nella scena. Il calcolo è locale.

![Scultura a sinistra, 576 quad disegnati al centro, risultato automatico da 910 quad a destra](organic.png)

*La stessa forma in tre lavorazioni. A sinistra la superficie iniziale, al centro sette sezioni guidate unite da 576 quad, a destra il volume chiuso generato automaticamente con 910 quad.*

## Installazione

1. Scarica **quadrafit-0.11.0.zip** dal [pacchetto della versione 0.11.0](downloads/0.11.0). Lascia il file compresso. Gli archivi Source code contengono l'intero progetto e servono allo sviluppo.
2. In Blender apri **Edit → Preferences → Get Extensions**, usa il menu in alto a destra e scegli **Install from Disk**. Seleziona lo ZIP e abilita l'estensione.
3. In **Object Mode** seleziona una mesh, porta il mouse nella vista 3D e premi **N**. Apri **QuadraFit**.

## Novità della versione 0.11

Su una manica, un anello può attraversare più pannelli di tessuto. Ora puoi [vedere la differenza tra il pannello e l’anello completo](GUIDA.md#cuciture-e-flussi-chiusi). QuadraFit indica se ciascun flusso è aperto o chiuso e conta ogni quad una sola volta.

QuadraZone conserva le cuciture marcate, gli spigoli netti e le guide quando estrai una parte. QuadraClean protegge le cuciture marcate durante la saldatura. Nel recupero del colore, QuadraClean e QuadraTexture rispettano la modalità di estensione del nodo immagine. [Confronto con la versione precedente](TESTS.md#regressioni-della-versione-0110).

## Texture, patch e parti aperte

**[QuadraTexture 1.1](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.11.0/downloads/0.11.0/quadratexture-1.1.0.zip)** funziona da solo. Le stesse funzioni sono incluse in **[QuadraClean 1.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.11.0/downloads/0.11.0/quadraclean-1.2.0.zip)**. Conserva il modello originale con UV e immagine. Usa **Voxel + texture su copia** per creare una nuova mesh con il colore riproiettato, oppure **Ripristina texture** sul risultato di un remesh esistente. [Guida alla texture](QUADRACLEAN.md#ripristinare-il-colore-dopo-il-remesh).

QuadraFit offre i profili **Abiti aperti** e **Foglie**. In Object Mode scegli **Patch e flussi**. In Edit Mode seleziona un quad e premi **Flussi del quad attivo**. [Guida illustrata ed errori di QuadriFlow](GUIDA.md#patch-e-flussi).

| Patch della griglia | Due direzioni dal quad bianco |
| --- | --- |
| ![Patch colorate](docs/patches.png) | ![Flussi rosso e azzurro](docs/strips.png) |

## Togliere il reticolo e riunire superfici divise

[Scarica QuadraClean 1.2](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.11.0/downloads/0.11.0/quadraclean-1.2.0.zip) · [Guida alla pulizia dei GLB](QUADRACLEAN.md)

QuadraClean è un’estensione separata. In **N → QuadraClean** prova prima **Vista pulita**. Per correggere le divisioni della mesh crea una copia con **Salda e leviga** oppure usa **Salda e uniforma densità** per ridistribuire anche i punti. Puoi esportare la sola copia in GLB.

## Selezionare una zona e rifare i quad

![Schema del clic su una giacca e dell’aggiunta della manica](docs/zone.svg)

Installa anche **QuadraZone** per isolare un capo con il mouse. In **N → QuadraZone** premi **Mappa densità** e clicca al centro di un pannello. Aggiungi con **Maiusc**, sottrai con **Ctrl**. Premi **Invio** per rifinire la selezione in Edit Mode. Con **Estrai e retopologizza** ottieni una copia della zona e un risultato separato a quad. La sorgente rimane nella scena. QuadraZone da solo consente la selezione e l’estrazione.

**[Buchi nella selezione](GUIDA.md#recuperare-i-buchi-nella-selezione)** — Premi **H** durante l’anteprima oppure **Seleziona buchi interni** in Edit Mode. Il comando combinato recupera anche le facce mancanti sulla copia. QuadraFit può chiudere piccoli fori residui prima della retopologia. Per conservare piccole aperture intenzionali scegli **Chiudi piccoli fori → Disattivato**.

In QuadraFit **Densità originale** influenza la distribuzione dei quad. **Simmetria X** risolve il lato positivo e condivide il bordo centrale con la metà riflessa. **Smooth geometrico** aggiunge una suddivisione reversibile sui risultati con pochi quad.

[Guida grafica alla selezione](GUIDA.md#selezionare-abiti-e-superfici-con-quadrazone) · [Densità](GUIDA.md#distribuire-i-quad-in-base-alla-densità) · [Simmetria e smooth](GUIDA.md#simmetria-x-e-smooth)

## Ricostruzione locale da immagine

In **Parti e ricostruzione AI** premi **Individua parti** e scegli la zona da correggere, oppure seleziona direttamente le facce. **Dividi copie** crea fino a 15 pezzi selezionabili su un bipede. Il riconoscimento usa i pesi del rig e le proporzioni della mesh.

Con **Installa TripoSR locale** aggiungi il motore opzionale da circa 436 MB più librerie. Richiede Python 3.11–3.13. Ritaglia la foto della sola zona, scegli **Ricostruisci da immagine**, allinea la nuova superficie e premi **Adatta su copia**. Il cursore **Prima / dopo** conserva il controllo sulla modifica. Il retro è stimato. La copia mantiene la topologia di partenza e non può separare dita fuse o aggiungere articolazioni.

[Guida alla selezione e alle reference](GUIDA.md#ricostruire-una-parte-da-una-foto) · [TripoSR di Tripo AI e Stability AI](https://huggingface.co/stabilityai/TripoSR) · [Esportazione ONNX di fernandotonon](https://huggingface.co/fernandotonon/QtMeshEditor-triposr-onnx)

## Animazione corporea

Seleziona una mesh intera in posa A e usa **Animazione · Bipede FK → Retopologia completa**. Il nuovo motore costruisce anelli integrati per occhi, bocca, gomiti, polsi e ginocchia. Aggiunge un rig FK di 16 o 18 ossa, pesi normalizzati e otto shape key correttive. Prova automaticamente otto pose. **Seleziona anelli anatomici** mostra le zone controllate e **Entra in Pose Mode** apre lo scheletro.

Il profilo è studiato per bipedi stilizzati rivolti verso −Y con Z in alto e piedi separati. Crea un guscio unico, con vestiti incorporati e dita lunghe unite. L'animazione facciale, le dita indipendenti e la simulazione degli abiti richiedono lavorazioni aggiuntive. Controlla il render e la deformazione nelle pose che userai.

[Guida al rig](GUIDA.md#animare-un-personaggio-con-bipede-fk) · [Criteri, fonti e prove di deformazione](ANIMAZIONE.md)

## Profili pronti

Scegli **Ottimale** per una prima prova da 6.000 quad, **Character** per un personaggio da 16.000 quad con curvatura, UV e pesi, oppure **Solidi geometrici** per 4.000 quad con spigoli vivi e senza ricostruzione volumetrica. Regola il budget dopo aver scelto il profilo e premi **Retopologia completa**. La [guida pratica](GUIDA.md) descrive i comandi e il controllo del risultato.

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
- **Animazione**. Per una retopologia generica senza il nuovo rig, prova la regolazione rapida Animazione e dipingi le zone di flessione prima del calcolo. Usa **Seleziona poli interni** per controllare i vertici con valenza diversa da quattro. Prova le deformazioni con il rig prima di approvare la mesh.

| Motore | Quando utilizzarlo |
| --- | --- |
| Automatico | Prima prova su un modello intero. Confronta i candidati compatibili e usa Gabbia come recupero. |
| Bipede FK | Personaggio stilizzato intero in posa A. Ricostruisce i raccordi, genera il rig e valuta le pose. |
| Flusso organico | Sculture asimmetriche e ramificate. Abbina triangoli per forma e curvatura, affina la griglia, verifica pieghe e incroci tra facce prive di vertici in comune. |
| Sezioni | Volumi organici allungati e chiusi, con un solo contorno trasversale. Crea anelli e due calotte a quad. Disattiva spigoli vivi e simmetria. |
| Gabbia | Forme ramificate, superfici aperte, oggetti con più componenti. Può introdurre molti poli. |
| QuadriFlow | Confronto tra più esecuzioni del risolutore integrato in Blender, con rifinitura e controllo topologico. |

Flusso organico, Sezioni e Gabbia funzionano indipendentemente da QuadriFlow. I profili Bozza, Organico, Meccanico e Animazione regolano tentativi, rilassamento, curvatura, spigoli, uso delle maschere e pesi. Il motore rimane quello scelto.

## Disegno sulla scultura

In **Retopologia a mano libera** scegli il tipo di tratto, regola **Quad per fila** e premi **Disegna sulla scultura**. Usa il tasto sinistro per tracciare almeno due linee in sequenza sulla superficie. Le linee arancioni vincolano le file della nuova mesh. Il reticolo azzurro mostra l'anteprima.

| Tratto | Esempio |
| --- | --- |
| Fascia | Traccia due o più linee aperte lungo una guancia o una piega. |
| Anelli | Disegna contorni chiusi, uno dentro l'altro, intorno a un occhio o alla bocca. Il tratto viene chiuso automaticamente. |
| Bipede FK | Personaggio stilizzato intero in posa A. Ricostruisce i raccordi, genera il rig e valuta le pose. |
| Flusso organico | Sculture asimmetriche e ramificate. Abbina triangoli per forma e curvatura, affina la griglia, verifica pieghe e incroci tra facce prive di vertici in comune. |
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
