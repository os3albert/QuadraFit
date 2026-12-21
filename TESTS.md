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

## Riproduzione

Con Blender nel PATH, dalla radice del progetto esegui `make build`, `make test` e `make demo`. Per scegliere un eseguibile imposta `BLENDER=/percorso/blender`. Comandi equivalenti per compilazione e test di base

```sh
mkdir -p dist
blender -b --command extension build --source-dir quadrafit --output-dir dist
blender -b --command extension validate dist/quadrafit-0.4.0.zip
blender -b --factory-startup --python-exit-code 1 -P tests/smoke.py
blender -b --factory-startup --python-exit-code 1 -P tests/advanced.py
blender -b --factory-startup --python-exit-code 1 -P tests/repair.py
blender -b --factory-startup --python-exit-code 1 -P tests/organic.py
```

Con la riparazione disabilitata il test di rifiuto della mesh non manifold produce intenzionalmente un messaggio di errore. Verifica le righe finali di successo e il codice di uscita. I test includono materiali, scala non uniforme, simmetria X, modificatori, maschere, guide, cancellazione del processo, pesi, UV, elaborazione multipla, patch, poli, modifica delle curve e orientamento.

Per simulare il disegno su una finestra separata esegui `blender --factory-startup --enable-event-simulate -P tests/viewport.py`. Il processo termina automaticamente. Controlla la riga `Viewport tests passed`. Il test disegna due tratti sul cubo, verifica 24 quad e avvia l'operatore automatico nella vista. Su Linux senza monitor si può usare Xvfb.

La demo con il nodo si genera con `blender -b --factory-startup -P tests/demo.py`. La demo organica si ottiene con `blender -b --factory-startup -P tests/organic.py -- --demo`. Per renderizzare gli spigoli usa `blender -b dist/QuadraFit-organico.blend -P tests/preview.py`.
