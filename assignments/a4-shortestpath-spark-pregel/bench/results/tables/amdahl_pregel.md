> **Pregel+.** Only the computation divides across workers, so Load and Dump count as serial. On 1 node they take 0.4713s and 0.1421s of the 1.6062s Total (@tbl-pregel):
>
> $$s = \frac{0.4713 + 0.1421}{1.6062} \approx 0.3819 \qquad S(2) = \frac{1}{0.3819 + \frac{0.6181}{2}} \approx 1.45$$
>
> The measured speedup on 2 nodes is 1.12. The law assumes the serial part stays fixed, but Load and Dump grew from 0.613s to 0.851s.
