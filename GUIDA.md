# QuadraFit 0.6 · Guida pratica

[Scarica lo ZIP per Blender](https://raw.githubusercontent.com/os3albert/QuadraFit/v0.6.0/downloads/0.6.0/quadrafit-0.6.0.zip) · [Scene di esempio](downloads/0.3.0) · [Misure e test](TESTS.md)

Per un personaggio da animare vai a [Bipede FK](#animare-un-personaggio-con-bipede-fk). Per le altre forme segui i passaggi qui sotto.

## Prima retopologia

1. Usa Blender 4.3 o successivo. In **Edit → Preferences → Get Extensions**, apri il menu in alto a destra, scegli **Install from Disk** e seleziona lo ZIP ancora compresso. Su Mac, se Safari ha estratto il file, riscaricalo disabilitando l'apertura automatica dei file sicuri. Dopo un aggiornamento riavvia Blender e verifica che QuadraFit sia attivo.
2. Per un file GLB usa **File → Import → glTF 2.0**. In **Object Mode** seleziona la mesh, porta il mouse nella vista 3D e premi **N → QuadraFit**. Se hai selezionato un oggetto vuoto, scegli la mesh figlia nell'Outliner.
3. Per una scultura di personaggio senza generazione del rig premi **Character**. Lascia **Motore → Automatico**, **Simmetria → Asimmetrica**, **Ripara mesh sulla copia** e **Ricostruzione → Automatica**. Modifica **Quad desiderati** dopo aver applicato il profilo.
4. Premi **Retopologia completa** una sola volta. Il calcolo usa un secondo processo locale di Blender. Segui la barra di stato. **Esc** interrompe il lavoro. La sorgente resta nella scena.
5. Con il nuovo oggetto selezionato premi **Alterna reticolo e solido**. Osserva il profilo da più angoli, soprattutto mani, palpebre e contatti con gli abiti. Per rifare la prova seleziona di nuovo la sorgente nell'Outliner.
6. Per impostazione iniziale il render usa la sorgente. **Alterna mesh nel render** cambia quale delle due mesh viene renderizzata. Controlla le icone della camera se hai creato più versioni. Per esportare solo la retopologia selezionala e usa **Selected Objects** nelle opzioni di esportazione.

Se hai più oggetti, selezionali e attiva **Tutte le mesh selezionate**. Con tre oggetti e 6.000 quad il budget complessivo è circa 18.000. Ogni oggetto riceve una mesh distinta. Esc conserva gli oggetti già elaborati.

## Scegli il profilo

| Profilo | Obiettivo per oggetto | Impostazioni | Quando usarlo |
| --- | ---: | --- | --- |
| **Ottimale** | 6.000 quad | 2 tentativi, 3 passi, volume automatico | Prima prova, oggetti misti e sculture generiche |
| **Character** | 16.000 quad | 2 tentativi, 4 passi, curvatura 0,35, UV e pesi | Personaggi e superfici morbide con dettagli irregolari |
| **Solidi geometrici** | 4.000 quad | 3 tentativi, spigoli vivi, nessun rilassamento, volume disattivato | Spigoli netti, pannelli e fori da mantenere |

I profili attivano materiali, contorni aperti, riparazione e controllo topologico. Il target è indicativo. Il numero di tentativi riguarda i motori che provano più varianti. **Regolazioni rapide** modifica solo alcuni parametri del profilo attivo.

## Animare un personaggio con Bipede FK

**Quando usarlo.** È pensato per un bipede stilizzato in posa A con braccia distanti dal busto, gambe e mani riconoscibili e dita lunghe unite. Usa una singola mesh a figura intera. Controlla gli assi locali dell'oggetto. Z punta in alto e il viso guarda verso −Y. Se necessario, orienta il personaggio e applica rotazione e scala su una copia con **Ctrl+A → Rotation & Scale**.

1. Seleziona la scultura in **Object Mode**. Premi **N → QuadraFit → Animazione · Bipede FK**. Per un modello con mani a manopola prive di pollice, disattiva **Pollici separati**.
2. Premi **Retopologia completa**. Il profilo imposta un budget di 14.500 quad. Il motore seleziona un livello discreto in funzione del target. Le diramazioni dei pollici cambiano il totale. Durante la creazione del rig Blender può fermarsi per alcuni secondi.
3. Il pannello riporta otto prove. Un segno di spunta indica che per quella posa i controlli geometrici sono passati. Le percentuali misurano il minimo e il massimo delle lunghezze degli spigoli rispetto al riposo. Per esempio 60%–140% indica una compressione e un allungamento massimi del 40%. Gli avvisi segnalano incroci tra facce separate, quad concavi o spigoli fuori dall'intervallo 50–150%.
4. Premi **Seleziona anelli anatomici** per controllare occhi, bocca, gomiti, polsi e ginocchia in Edit Mode. Premi **Tab** per tornare alla mesh. Se gli anelli del volto sono fuori centro, seleziona la sorgente e ritocca **Riferimenti del volto** prima di ricalcolare. Il mento usa la scala normalizzata da −1 ai piedi a +1 in cima alla testa. Zero attiva la stima. Altezza occhi e bocca usano il riferimento del volto prima dell'adattamento, con mento a 0,45 e sommità a 1.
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
- **Lamine, abiti separati o fori intenzionali**. Scegli **Disattivata** e prova **Gabbia** o **QuadriFlow**. La ricostruzione volumetrica può saldare parti vicine, chiudere aperture ed eliminare dettagli interni. Per parti indipendenti conviene elaborare oggetti distinti.
- **Dita fuse o pieghe sparite**. In Volume prova **Risoluzione volume** 384 e aumenta il budget di quad. Zero sceglie la risoluzione in automatico. Un valore maggiore richiede più tempo e memoria. Controlla il risultato anche sul retro.

Il controllo topologico confronta componenti, caratteristica di Eulero e contorni con la superficie di lavoro riparata. Quando appare **Volume ricostruito**, il riferimento è già il volume. Verifica la variazione delle componenti mostrata nel pannello prima di approvarlo.

## Flusso e asimmetria

**Automatico** sceglie tra le soluzioni compatibili. **Flusso organico** lavora indipendentemente da QuadriFlow. Abbina triangoli, crea una griglia di quad e la adatta alla superficie. Sceglilo direttamente per una scultura ramificata senza vincolo di simmetria. Per una forma allungata e chiusa prova **Sezioni**. Per imporre simmetria scegli Automatico e l'asse locale desiderato.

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
