# QuadraFit 0.20 · Prove della candidata

Questa è una copia di lavoro. La [release distribuita](https://github.com/os3albert/QuadraFit/releases/tag/v0.19.0) resta la 0.19.0. I risultati qui descritti provengono dalla precedente sessione con gli ZIP installati su Blender 5.2.2 LTS, Linux. I sorgenti di questo ramo sono stati ripristinati dalle modifiche registrate in quella sessione. Prima del rilascio occorre ricostruire e verificare gli archivi da questo commit.

| Estensione | Riferimento | Candidata | Intervento |
| --- | --- | --- | --- |
| QuadraFit | 0.19.0 | 0.20.0 | Confronto indipendente delle orbite |
| QuadraZone | 1.4.2 | 1.4.3 | Selezione su orli lunghi |
| QuadraClean | 1.3.2 | 1.3.3 | Interpolazione cubica del colore |
| QuadraTexture | 1.2.2 | 1.3.0 | Stesso campionatore autonomo |

## Occhi e profilo del naso

Scegli **Character**, simmetria **X** e **Anelli occhi e bocca**. Controlla il risultato con **Patch e flussi** e poi in Edit Mode. Con le tre chiavi del viso a zero, muovi prima una palpebra alla volta, poi abbina il sorriso. Verifica la direzione degli spigoli e la distanza dal modello di partenza anche a tre quarti.

Una griglia speculare può aderire bene a un solo lato della scultura. Esempio sintetico con spostamento in profondità di 0,002 e un blocco per 0,001 di errore RMS.

```text
            Riposo          Proposta
Occhio +X   ████  0,004     ██   0,002    migliora
Occhio −X   █     0,001     ███  0,003    peggiora
```

La candidata scarta questa proposta. La finestra di ricerca viene riflessa ma i punti vengono letti sul lato effettivo della sorgente. Il motore controlla i due errori all’inserimento, nella rifinitura delle file, nel recupero dei dettagli e nell’adattamento del naso. Il controllo finale dei raccordi confrontava già i due lati. I valori sono in `best.facial_rms.eye` e `best.facial_rms.eye_neg_x` nelle statistiche dell’oggetto.

**Regressione scartata.** Bloccare tutti i contatti esterni delle due orbite può impedire l’adattamento del naso. Se la prima prova fallisce, il motore riparte dalle coordinate iniziali e allenta il blocco solo sui raccordi esterni aggiuntivi del lato −X. Conserva fissi gli anelli e controlla nuovamente i due occhi, la bocca e il naso. Se anche la seconda prova fallisce conserva la geometria già accettata. Il passaggio non cambia la connettività degli anelli e non sposta i poli per creare nuovi percorsi.

La [prova iniziale](https://github.com/os3albert/QuadraFit/blob/2c75069101f61409179250672f094941f6605392/docs/prova-occhi-bilaterali.md) isolava la regola matematica. Ora [bilateral.py](../tests/bilateral.py) usa il BVH di Blender e il calcolo degli errori del motore su quattro superfici piane. Usa 49 punti per area, 81 coppie di profondità e 6 spostamenti. La tolleranza locale di 0,00001 è una scelta del progetto.

| Misura sintetica | Prima | Dopo |
| --- | ---: | ---: |
| Peggioramenti sfuggiti alla regola locale | 116 su 404 | 0 su 404 |
| Spostamenti validi conservati | 82 su 82 | 82 su 82 |

Questi conteggi riguardano una regola locale. [facial.py](../tests/facial.py) esercita separatamente l’operatore completo sul manichino, con verifica di anelli, simmetria delle facce, chiavi e anteprima. Restano da verificare il contatto palpebra-bulbo e le commissure della bocca su rig reali.

## Orli ad alta densità

Con **QuadraZone** clicca da entrambi i lati di un orlo, controllando il margine e la protezione dei materiali. Nella prova con 380 quad aperti e 300 molto fitti, ogni lato ha un punto di partenza. L’area centrale restava irraggiungibile dopo 128 passaggi.

```text
Prima     [ 164 facce A ][ 52 escluse ][ 164 facce B ]
Dopo      [     190 facce A    ][     190 facce B    ]
Materiale [   175 facce A   ][       205 facce B     ]
```

Una visita in ampiezza completa i collegamenti rimasti dopo i passaggi vettoriali. La prova include un cambio di materiale all’interno della fascia. Le facce vengono assegnate per adiacenza senza chiudere il bordo della mesh. Il costo cresce con i collegamenti residui.

## Colore dopo il remesh

Se il nodo **Image Texture** della sorgente usa **Cubic**, lascia la modalità attiva e usa **Ripristina texture**. Il filtro campiona 4 × 4 pixel applicando Repeat, Extend, Mirror o Clip a ogni campione. Smart continua a usare l’approssimazione bilineare. Il test copre il colore di base, senza equivalenza garantita per l’intero shader o per la gestione del colore del render.

Un solo pixel bianco su un’immagine nera da 5 × 5 produce questi pesi attorno al centro. Le matrici vanno divise per 36.

```text
Prima                  Dopo
 0   0   0              1   4   1
 0  36   0              4  16   4
 0   0   0              1   4   1
```

Il centro passa da 1 a 0,444444. L’errore massimo assoluto sui 25 valori di questa prova passa da 0,555556 a zero. [seams.py](../tests/seams.py) verifica anche il risultato dell’atlante con due colori e la mappa UV di render. [atlas.py](../tests/atlas.py) esercita la copia Voxel e il recupero del colore.

## Metodo e costo

- [libigl, point_mesh_squared_distance](https://github.com/libigl/libigl/blob/main/include/igl/point_mesh_squared_distance.cpp) ricava distanze quadratiche con un albero AABB. Qui si interrogano i punti più vicini tramite il BVH di Blender e si aggregano gli errori per regione.
- [Cycles, interp_cubic](https://github.com/blender/blender/blob/main/intern/cycles/kernel/util/image.h#L268-L306) usa pesi cubici per asse e centra i campioni sul pixel. QuadraClean usa le basi B-spline uniformi in NumPy sul colore dell’immagine. Entrambi i riferimenti sono stati studiati senza importare codice esterno.
- Su Blender 5.2.2, in dieci ripetizioni con altri processi attivi, la mediana per la fascia da 380 facce è passata da 2,53 a 4,33 ms. Per 65.536 campioni Cubic su 256 × 256 pixel è passata da 11,14 a 54,23 ms. Il secondo confronto misura il costo del filtro a sedici campioni rispetto alla precedente approssimazione a quattro. I tempi dipendono dal carico.

## Ripetere e verificare

Dalla radice eseguire `make build` e `make test`. Per la verifica degli ZIP installare i quattro archivi prodotti in un profilo vuoto, abilitare le estensioni e rilanciare gli script del target test senza `--factory-startup`. Esempio per le prove mirate

```sh
blender -b --python-exit-code 1 -P tests/bilateral.py
blender -b --python-exit-code 1 -P tests/facial.py
blender -b --python-exit-code 1 -P tests/seams.py
blender -b --python-exit-code 1 -P tests/atlas.py
```

Conservare il confronto degli ZIP con i sorgenti, le misure in posa e i controlli di compatibilità prima di contrassegnare una release.
