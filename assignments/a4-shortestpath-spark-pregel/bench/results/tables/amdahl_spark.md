> **Spark.** The tasks divide across cores, and the driver's scheduling between them stays serial. On 1 core the tasks ran for 160.93s of the 165.21s timed (@tbl-rounds):
>
> $$s = \frac{165.21 - 160.93}{165.21} \approx 0.0259 \qquad S(12) = \frac{1}{0.0259 + \frac{0.9741}{12}} \approx 9.34$$
>
> The measured speedup is 2.82. The law assumes the task time stays fixed, but it grew to 456.5s on 12 cores.
