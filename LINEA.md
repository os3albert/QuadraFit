# Linea 1.0 · Retopology

[Scarica lo ZIP per Blender](https://raw.githubusercontent.com/os3albert/QuadraFit/linea-v1.0.0/downloads/linea-1.0.0/linea-1.0.0.zip) · [Controlla SHA-256](downloads/linea-1.0.0/SHA256SUMS)

**Estensione autonoma per Blender 4.3 e successivi.** Puoi tenerla insieme a QuadraFit. Funziona in locale con il Python di Blender e non richiede modelli AI, account o download aggiuntivi.

![A sinistra la forma asimmetrica inclinata, a destra il risultato della riflessione della metà positiva. Griglie effettive della stessa forma sintetica, viste di fronte.](docs/linea.png)

## In meno di un minuto

1. Apri **Modifica → Preferenze → Add-on → menu in alto a destra → Installa da disco**. Scegli lo ZIP ancora compresso e attiva **Linea**.
2. In modalità Oggetto seleziona la mesh. Linea usa l’oggetto attivo nella forma visibile, inclusi i modificatori valutati e la posa corrente. Parti dalla posa di riposo se intendi creare una base per un rig.
3. Nella vista 3D premi **N → Linea**. Imposta il budget e scegli come trattare i lati. Per partire prova 30.000 quad con un personaggio intero o 4.000 con un oggetto semplice.
4. Premi **Retopology**. Puoi ruotare la vista ed esaminare l’avanzamento. **Esc** annulla il calcolo. Attendi prima di modificare la scena.
5. Con **Reticolo** alterna la griglia e la superficie liscia. Seleziona l’originale dall’Outliner per una seconda prova. **Ctrl Z** o **Cmd Z** annulla l’operazione.

| Pulsante | Cosa succede |
| --- | --- |
| **Libera** | Risolve la superficie intera senza imporre corrispondenze. Adatta a espressioni, capi irregolari e oggetti diversi sui due lati. Le piccole differenze possono attenuarsi. |
| **X, Y, Z** | Costruisce la metà positiva lungo l’asse locale scelto. La riflette rispetto al centro degli ingombri locali e salda la linea centrale. La metà negativa viene sostituita. Un accessorio laterale può spostare il centro. |

**L’originale viene nascosto nella vista e resta attivo nel render.** La nuova mesh parte esclusa dal render. Se vuoi usarla come sostituta, prepara i materiali, attiva la sua icona fotocamera e disattiva quella dell’originale. La prima versione produce geometria. UV, texture, pesi, shape key e armatura rimangono sull’originale.

## Come leggere la griglia

Osserva la sagoma di lato e poi segui gli spigoli in modalità Modifica. Nei vertici interni con quattro spigoli, le due direzioni proseguono attraverso i lati opposti del ventaglio di facce. Nei poli questa corrispondenza può interrompersi. Un numero basso di poli da solo non assicura anelli concentrici su labbra e palpebre. Verifica le zone di piega prima del rig. Per collocare anelli a mano puoi usare gli strumenti guidati di [QuadraFit](GUIDA.md).

Se il risultato perde un dettaglio, riparti dalla scultura e aumenta il budget. Se mancano elementi solo da un lato, scegli **Libera**. Se il calcolo si ferma, controlla superfici sovrapposte, componenti minuscole, spigoli condivisi da più di due facce e orientamento delle normali. Gli import molto frammentati possono richiedere una superficie volumetrica di lavoro che può fondere strati vicini o colmare piccoli fori. Per una giacca è preferibile una singola superficie continua con orli ben definiti.

## Cosa calcola il pulsante

- **Griglia di partenza.** Linea usa QuadriFlow di Blender sul modello ripulito oppure su una superficie temporanea per import molto frammentati. Verifica i quad, il numero di componenti, la caratteristica di Eulero e i contorni rispetto alla superficie di lavoro. Riprova fino a tre volte se il budget è lontano o la griglia ha difetti come poli interni a due spigoli. Accetta al massimo il 20% di scarto dal budget.
- **Nuove file.** Sulle superfici chiuse da almeno 4.000 quad richiesti usa una griglia più rada e genera quattro quad per ogni cella con punti condivisi. La connettività iniziale determina ancora i percorsi lunghi. Le aperture regolari seguono il percorso diretto e il rilassamento blocca il bordo della griglia risultante.
- **Flusso.** Il modulo [weave.py](linea/weave.py) ricava le coppie di spigoli opposti dalla connettività, misura il cambio di direzione sul piano tangente e ridistribuisce i vertici in base a curvatura e densità di campionamento. Alterna la regolarizzazione con la proiezione verso l’originale e la correzione degli scarti dalla scultura verso le facce. Non riconosce semanticamente naso, dita o articolazioni.
- **Protezione.** Riduce o annulla gli spostamenti locali che ripiegano i quad o provocano contatti tra facce senza vertici in comune. In simmetria corregge anche i gemelli. Ricontrolla il risultato alla precisione di Blender. Questi controlli non escludono ogni possibile contatto fra facce adiacenti.

Le soglie sono scelte empiriche di Linea. La distribuzione della scultura, la versione di Blender e il calcolo nativo possono cambiare la griglia. Per la suddivisione ho consultato le [maschere Catmull–Clark di OpenSubdiv](https://github.com/PixarAnimationStudios/OpenSubdiv/blob/release/opensubdiv/sdc/catmarkScheme.h). Linea calcola i pesi interni con NumPy e aggiunge limiti locali, accoppiamento speculare e aderenza alla superficie. Nessun codice OpenSubdiv è incluso. Le funzioni di pulizia, ricostruzione e simmetria provengono da questo repository, con licenza GPL-3.0-or-later.

## Prove riproducibili

Usa `make test-linea` con Blender nel PATH. Per provare l’installazione, installa lo ZIP in un profilo pulito e lancia `blender -b --python-exit-code 1 -P tests/linea.py` dalla radice del repository.

- [Prova completa](tests/linea.py) con una sporgenza su un solo lato, scala non uniforme, Libera e tutti e tre gli assi, toro, cilindro aperto e rifiuto della scala nulla. Verifica la corrispondenza delle facce riflesse, l’integrità dell’originale e i contatti.
- [Prova del flusso](tests/linea_flow.py) su una manica sintetica perturbata apposta. In Blender 4.3.2 la deviazione media delle file scende da 13,02° a 0,20° e il 95° percentile da 35,02° a 0,49°. Dopo la suddivisione i 3.072 quad superano le pieghe analitiche di 30°, 60° e 90° senza inversioni o intersezioni rilevate tra facce disgiunte. A 90° il rapporto minimo fra lunghezza in posa e a riposo è 0,813. Il test isola il rilassamento su una griglia regolare e non predice la qualità di un rig facciale.
