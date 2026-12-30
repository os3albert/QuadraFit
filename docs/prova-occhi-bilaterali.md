# Occhi simmetrici su una sorgente asimmetrica

**Prova di regressione del criterio locale della 0.19.0** · Eseguita in JavaScript su dati sintetici. La prova isola la decisione sull’errore RMS. Restano da misurare in Blender la griglia, il comportamento degli altri controlli e le pose.

## Dove si perde l’informazione

La [costruzione degli anelli](https://github.com/os3albert/QuadraFit/blob/v0.19.0/quadrafit/facial.py#L401) riflette in X la geometria dell’occhio. La distanza dal modello originale può essere diversa sui due lati.

1. Durante [l’inserimento](https://github.com/os3albert/QuadraFit/blob/v0.19.0/quadrafit/engine.py#L258-L267), il motore accetta un aumento locale dell’RMS fino a 0,00001 nelle coordinate del risolutore. [face_errors](https://github.com/os3albert/QuadraFit/blob/v0.19.0/quadrafit/engine.py#L582-L598) campiona solo l’occhio +X, oltre a naso e bocca. La [rifinitura del profilo](https://github.com/os3albert/QuadraFit/blob/v0.19.0/quadrafit/engine.py#L392-L423) riusa la stessa selezione e un elenco esplicito di regioni da proteggere.
2. [Il controllo dei raccordi](https://github.com/os3albert/QuadraFit/blob/v0.19.0/quadrafit/junctions.py#L43-L61) campiona già le due orbite separatamente. A quel punto si confronta con la mesh ottenuta dopo l’inserimento. Un danno preesistente può quindi sfuggire al confronto.

## Esempio minimo

La griglia simmetrica si sposta lungo Y da 0 a 0,002. Le due superfici sorgente si trovano rispettivamente a 0,004 e −0,001. Ogni blocco rappresenta 0,001 di errore RMS.

```text
                 Prima       Proposta
Occhio +X        ████        ██          migliora
Occhio −X        █           ███         peggiora
```

Qui anche la media dei due RMS resta uguale. La condizione sperimentale richiede che **ciascun lato** rispetti il limite. In caso contrario si conserva la griglia precedente. Per una simmetria intenzionalmente ricavata da un lato dominante va studiato separatamente il rischio di scartare troppi anelli.

## Metodo

Il [sorgente di libigl](https://github.com/libigl/libigl/blob/main/include/igl/point_mesh_squared_distance.cpp) usa un albero AABB per ottenere le distanze quadratiche punto-superficie. Licenza MPL-2.0, nessun codice importato. QuadraFit usa un BVH. Per questa prova si può calcolare esattamente la distanza a un piano che copre l’intera finestra. Il codice seguente è originale.

Si usano 49 punti per lato, larghezza di riferimento 1, due ellissi di raggi 0,27 e 0,20 centrate a X = ±0,4 e Z = 0. Tutti i punti superano il filtro di profondità per ipotesi. Le 81 coppie di profondità e i 6 movimenti generano 486 configurazioni. La classificazione attesa usa distanze intere, indipendenti dai calcoli in virgola mobile. La tolleranza è quella del progetto in questa fase. Non esprime uno standard per l’animazione.

| Criterio locale | Casi validi conservati | Peggioramenti sfuggiti |
| --- | ---: | ---: |
| Solo +X | 82 / 82 | 116 / 404 |
| +X e −X separati | 82 / 82 | 0 / 404 |

I 116 casi riguardano solo questo criterio. Non stimano la frequenza di difetti nel plugin completo.

## Prova riproducibile

Eseguire il blocco in una console JavaScript. L’ordine dei risultati è quello della tabella. Il blocco riproduce le due condizioni in modo indipendente e non importa il plugin.

```js
function provaOcchi() {
  const soglia = 0.00001;
  const assi = Array.from({length: 7}, (_, i) => i - 3);
  const punti = [];
  for (const lato of [1, -1]) {
    for (const i of assi) for (const j of assi)
      punti.push([lato * 0.4 + i * 0.04, j * 0.03, lato]);
  }
  function rms(lato, dx, sx, piano) {
    const zona = punti.filter(([x, z]) =>
      ((x - lato * 0.4) / 0.27) ** 2 + (z / 0.20) ** 2 < 1);
    if (zona.length !== 49) throw Error("Zona incompleta");
    const somma = zona.reduce((s, [, , segno]) =>
      s + ((segno > 0 ? dx : sx) - piano) ** 2, 0);
    return Math.sqrt(somma / zona.length);
  }
  const risultati = Array.from({length: 2}, () =>
    ({validi: 0, persi: 0, peggiorati: 0, sfuggiti: 0}));
  for (let a = -4; a <= 4; a++) for (let b = -4; b <= 4; b++) {
    for (const k of [-3, -2, -1, 1, 2, 3]) {
      const valido = [a, b].every(x => Math.abs(x-k) <= Math.abs(x));
      const passa = lato =>
        rms(lato, a/1000, b/1000, k/1000) <=
        rms(lato, a/1000, b/1000, 0) + soglia;
      [passa(1), passa(1) && passa(-1)].forEach((ok, i) => {
        const r = risultati[i];
        if (valido) { r.validi++; if (!ok) r.persi++; }
        else { r.peggiorati++; if (ok) r.sfuggiti++; }
      });
    }
  }
  const [prima, dopo] = risultati;
  if (prima.sfuggiti !== 116 || dopo.sfuggiti !== 0 ||
      risultati.some(r => r.persi || r.validi !== 82 || r.peggiorati !== 404))
    throw Error("Risultato inatteso");
  return risultati;
}
provaOcchi()
```

## Verifica di integrazione ancora necessaria

- Misurare anche −X sulla sorgente effettiva, con un identificatore separato in `facial_rms`. Estendere la maschera di protezione del profilo e il confronto esplicito di `fit_profile` allo stesso lato. Evitare di riflettere i campioni +X.
- Creare una coppia di superfici orbitali con profondità differenti e ripetere la prova invertendo i lati. Verificare le distanze prima dell’inserimento e alla fine dei raccordi. In caso di campioni insufficienti, verificare il ripristino della griglia.
- Sul manichino simmetrico verificare che gli anelli rimangano presenti. Confrontare i percorsi chiusi e la deviazione delle file dopo i raccordi e durante un battito parziale asimmetrico. Una riduzione dell’errore dovuta alla sola perdita degli anelli non costituisce un successo.
