# Quando la posa altera la misura degli spigoli

Prima di modificare i loop di un viso, conviene verificare quanta deformazione si ottiene applicando la stessa posa a una superficie perfettamente regolare. Questa prova diagnostica è separata dai test Blender della [versione 0.17.0](https://github.com/os3albert/QuadraFit/tree/v0.17.0).

![Palpebra e sorriso su quattro griglie. Gli spigoli arancioni sono fuori soglia.](facial_probe.svg)

## Lettura della prova

Una griglia piana di 24 × 24 quad rettangolari ha 1.200 spigoli e valenza interna quattro. Il rettangolo centrale di 16 × 16 quad riceve la legge di spostamento verticale di [stress in tests/facial.py](https://github.com/os3albert/QuadraFit/blob/ec00abe528dab5d52a6cdf8ca0fa08d0f9eb56da/tests/facial.py#L14-L55). Le sue dimensioni sono 4 × 2 unità. La maschera rettangolare è una semplificazione deliberata delle fasce del plugin.

In A, i punti esterni sono immobili. In B, il movimento del punto più vicino sul rettangolo si attenua linearmente verso il contorno esterno, sulla distanza in file misurata lungo l’asse con il maggior scarto. I punti del rettangolo centrale coincidono nelle due prove. Il bordo esterno resta fermo. Cambiano esclusivamente gli spostamenti del raccordo.

| Posa completa | A · spigoli fuori soglia | B · spigoli fuori soglia | Minimo A → B | Massimo A → B |
|---|---:|---:|---:|---:|
| Palpebra | 16 | 6 | 0,457 → 0,457 | 1,606 → 1,243 |
| Sorriso | 10 | 0 | 0,619 → 0,619 | 1,624 → 1,381 |

Il rapporto è la lunghezza in posa divisa per la lunghezza a riposo. Per questa diagnosi si segnalano valori inferiori a 0,5 o superiori a 1,5. Le soglie sono scelte di progetto. A metà corsa, su questa griglia, entrambe le condizioni danno zero spigoli fuori soglia. A posa completa nessun quad si inverte. L’area relativa minima resta 0,466 sulla palpebra e 0,664 sul sorriso, ben sopra il limite di 0,25 usato dal test Blender. Il solo controllo dell’area può quindi tralasciare spigoli molto compressi o allungati.

### Perché rimane la compressione centrale

Per un punto a metà larghezza della palpebra, con quota normalizzata z e intensità t, l’altezza in posa è `z − 0,56 t z exp(−2 z²)`. Sul segmento verticale tra 0 e 1/n il rapporto esatto è `1 − 0,56 t exp(−2/n²)`. A posa completa tende a 0,44 aumentando la risoluzione. Il raccordo esterno lascia invariata questa compressione. Una soglia fissa da sola non consente di attribuire il difetto alla connettività. Ridurre la risoluzione per far passare la soglia nasconderebbe il problema.

### Metodo e fonte

Ho consultato il [modificatore Corrective Smooth di Blender](https://github.com/blender/blender/blob/main/source/blender/modifiers/intern/MOD_correctivesmooth.cc), in particolare `calc_deltas` e `smooth_verts`. Blender confronta la forma di riposo con quella levigata e memorizza gli scarti in basi tangenti. Qui si separano invece il reticolo fisso a riposo e il campo di spostamento imposto, variando solo il supporto esterno del campo. Nessuna base tangente o levigatura della mesh. Il sorgente Blender è GPL-2.0-or-later. Nessun codice Blender riutilizzato. Il test segue la licenza GPL-3.0-or-later del progetto.

## Riproduzione

Il [test autonomo](../tests/facial_probe.mjs) usa solo JavaScript. Dalla radice del ramo di prova, con Node.js disponibile, si può rigenerare la tavola e confrontarla con quella salvata.

```sh
node tests/facial_probe.mjs > confronto.svg && cmp confronto.svg docs/facial_probe.svg
```

La prova controlla 12, 24, 36 e 48 quad per lato, a riposo, a metà corsa e a corsa completa. Sono 48 configurazioni includendo le due pose e i due raccordi. Il controllo verifica anche l’immobilità del bordo, la corrispondenza dei punti interni, la compressione centrale analitica e l’orientamento locale dei quad.

## Limiti e passaggio successivo

Questa prova è stata eseguita con V8 su dati sintetici. Non include un rig, la curvatura del viso, materiali, bulbi oculari o un volume chiuso. Non misura la qualità di una mesh prodotta dal plugin. Si deve mantenere il test originale con bordo netto come prova di stress. La prossima verifica in Blender deve affiancargli un raccordo sulla connettività reale, distinguendo i vertici interni da quelli di transizione e confrontando gli stessi spigoli con un rig. Prima di modificare la griglia vanno controllati entrambi i lati, le inversioni, i contatti e la perdita di volume anche in posa combinata.
