# QuadraFit

Estensione sperimentale per la retopologia automatica in Blender. Seleziona una mesh, indica quanti quad vuoi ottenere e confronta il reticolo generato con l'originale. Il calcolo avviene in locale tramite QuadriFlow, fornito da Blender.

**Versione 0.1.0** · Blender 4.3 o successivo con QuadriFlow · Testato su Blender 4.3.2 Linux in modalità background · GPL-3.0-or-later

## Installazione

1. Procurati `quadrafit-0.1.0.zip` oppure crealo con le istruzioni di compilazione sotto. Lo ZIP dei sorgenti del progetto ha una struttura diversa.
2. In Blender apri **Edit → Preferences → Get Extensions**, apri il menu in alto a destra e scegli **Install from Disk**. Seleziona lo ZIP senza estrarlo e abilita l'estensione.
3. Nella vista 3D seleziona una mesh in **Object Mode**, premi **N** e apri **QuadraFit**.
4. Imposta il target e premi **Genera retopologia**. Esc interrompe il processo in background. L'originale resta nella scena. Puoi riattivarlo dall'Outliner.

**Prima del rendering** controlla le icone della camera nell'Outliner. Nascondere l'originale nella vista lascia attivo il rendering di entrambi gli oggetti sovrapposti.

## Impostazioni consigliate

| Modello | Primo tentativo |
| --- | --- |
| Scultura chiusa | 4.000 quad, 3 tentativi, 2 passi di rilassamento |
| Oggetto meccanico | Preserva spigoli vivi, 0 o 1 passo di rilassamento |
| Superficie aperta | Preserva contorni aperti e controllo topologico attivi |
| Modello simmetrico | Scegli un asse locale e posiziona l'origine sul piano di simmetria |

Per un'anteprima rapida usa un solo tentativo. Per forme molto dettagliate aumenta prima il target, poi il numero di tentativi. I bordi e gli spigoli sono preferenze del risolutore. Una soglia troppo bassa può eliminare dettagli o produrre un errore. Per mesh con più parti conviene separare e trattare individualmente le parti piccole.

## Come viene scelta la mesh

- La mesh valutata include i modificatori visibili e la posa corrente. L'estensione ne esporta le coordinate locali, le facce e gli indici dei materiali in una cartella temporanea. Un secondo processo Blender con preferenze di fabbrica ed esecuzione automatica disattivata riceve questi dati. La cartella viene rimossa a fine lavoro o con Esc.
- Il motore compensa la scala degli assi, normalizza la diagonale, elimina elementi degeneri e ricalcola le normali. Rifiuta vertici e spigoli non manifold. Sono ammesse superfici con contorni aperti.
- Ogni tentativo varia il seed e adatta il target in base allo scostamento precedente. Il motore riunisce i vertici coincidenti sul piano di simmetria. Per impostazione predefinita scarta le varianti con numero di componenti, caratteristica di Eulero o numero di contorni diversi. Disattivando **Controllo topologico** puoi accettarle con penalità e avviso. Il controllo aggregato non rileva tutti i cambiamenti locali.
- Il rilassamento sposta i vertici nel piano tangente e li riproietta tramite un albero BVH. Rispetta i contorni e può bloccare gli spigoli. Le varianti prima e dopo questa fase competono fra loro.
- Il punteggio da minimizzare somma errore relativo sul target, doppio difetto medio di forma dei quad (1 − 16 × area / perimetro²), frazione di poli interni, 60 × RMS e 5 × picco. I pesi sono euristici. Le distanze sono campionate in entrambe le direzioni su vertici e centri delle facce e divise per la diagonale della mesh di partenza. Il picco è il massimo osservato sui campioni.
- Il risultato salva il confronto completo nella proprietà personalizzata `quadrafit_stats` in JSON. Le misure si riferiscono al momento della generazione.

## Prove

Esempio di una sessione su Blender 4.3.2. I risultati possono variare con versione e piattaforma.

| Mesh | Facce iniziali | Target | Quad ottenuti | RMS / diagonale |
| --- | ---: | ---: | ---: | ---: |
| Icosfera a scala non uniforme | 5.120 | 500 | 478 | 0,134% |
| Toro con due materiali | 6.144 | 1.000 | 1.003 | 0,112% |
| Griglia aperta | 2.500 | 1.000 | 1.024 | <0,001% |
| Nodo a trifoglio | 30.720 | 1.600 | 1.547 | 0,140% |

## Limiti

La superficie originale rimane disponibile per il baking. Il trasferimento dei materiali usa la faccia sorgente più vicina e può spostare i confini. UV, texture coordinate personalizzate, pesi, rig, shape key e stack di modificatori non vengono ricreati. Su Suzanne suddivisa il controllo rigoroso ha scartato varianti con contorni alterati. Verifica visivamente dita, zone sottili, occhi e bocca. Il punteggio non garantisce assenza di autointersezioni, edge loop anatomici o un ottimo globale. Per animazione serve una revisione manuale. Le mesh dense richiedono memoria per entrambe le istanze di Blender.

Il [manuale pubblico di Quad Remesher](https://exoside.com/quadremesher/quadremesher-doc/) ha fornito riferimenti funzionali per target, simmetria e spigoli. QuadraFit è un progetto indipendente basato sul [QuadriFlow di Blender](https://docs.blender.org/manual/en/latest/modeling/meshes/retopology.html). Non incorpora software di Exoside. Non implementa la densità dipinta e non è stato confrontato quantitativamente con il prodotto commerciale.

## Compilazione e test

Con Blender nel PATH, dalla radice del progetto esegui `make build`, `make test` e `make demo`, oppure i comandi equivalenti seguenti.

```sh
mkdir -p dist
blender -b --command extension build --source-dir quadrafit --output-dir dist
blender -b --command extension validate dist/quadrafit-0.1.0.zip
blender -b --factory-startup --python-exit-code 1 -P tests/smoke.py
blender -b --factory-startup --python-exit-code 1 -P tests/demo.py
```

I test includono simmetria X, modificatore Subdivision, preservazione dell'originale, assegnazione dei materiali e rifiuto di una mesh non manifold. Il messaggio di errore per quest'ultima è previsto. Verifica la riga finale `QuadraFit tests passed`. La demo salva in `dist/QuadraFit-demo.blend` un nodo triangolato e la sua retopologia affiancati.

Licenza in [quadrafit/LICENSE](quadrafit/LICENSE).
