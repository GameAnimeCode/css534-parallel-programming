|Variant|Partitions|1 core (s)|12 cores (s)|Speedup|vs. 169.9s|
|:--|:--|--:|--:|--:|--:|
|Original read|2|165.1|108.8|1.52|1.56|
|Partitions|1 per core|169.9|60.3|2.82|2.82|
|Cache|2|246.6|155.6|1.58|1.09|
|Partitions and cache|1 per core|358.2|79.1|4.53|2.15|

: Spark variants, medians. {#tbl-variants}
