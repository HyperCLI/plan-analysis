set terminal pngcairo size 1200,750 enhanced
set output 'b200_glm53_se_hitrate.png'
set title 'GLM-5.3 on SE B200 DCP2 ($/hr) vs OpenRouter providers as their cache warms'
set xlabel 'API provider cache hit rate'
set ylabel 'USD per hour for our measured workload (145M in/hr, 748K out/hr)'
set grid
set key outside right top
set xrange [0:1]
set yrange [0:123]
set arrow from 0.97, graph 0 to 0.97, graph 1 nohead lw 2 lc rgb 'orange'
set label 'our measured hit rate 97%' at 0.94, graph 0.93 right tc rgb 'dark-orange'
set label 'UNDERWATER: provider cheaper than our node' at 0.02, graph 0.80 tc rgb 'dark-red'
plot 37.121 lw 3 lc rgb 'black' title 'our node $37.12/hr', \
     'b200_glm53_se_hitrate.dat' using 1:6 with filledcurves y1=37.121 fs transparent solid 0.45 lc rgb 'red' notitle, \
     'b200_glm53_se_hitrate.dat' using 1:7 with filledcurves y1=37.121 fs transparent solid 0.45 lc rgb 'orange' notitle, \
     'b200_glm53_se_hitrate.dat' using 1:2 with lines lw 2 lc rgb 'blue' title 'official: Z.AI (1.4/0.26/4.4)', \
     '' using 1:3 with lines lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest: Pearl Research (0.5/0.03/1.5)', \
     '' using 1:4 with lines lw 1.5 dt 3 lc rgb 'purple' title 'median: Wafer (0.179/0.178/1.4)'
