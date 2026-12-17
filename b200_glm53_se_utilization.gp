set terminal pngcairo size 1200,750 enhanced
set output 'b200_glm53_se_utilization.png'
set title 'GLM-5.3 on SE B200 DCP2: $/1M tokens vs node utilization - how busy must it be'
set xlabel 'node utilization (fraction of measured 145.75M tok/hr capacity)'
set ylabel 'USD per 1M blended tokens'
set grid
set key outside right top
set xrange [0:1]
set yrange [0:1.2]
set arrow from 0.8078528493891209, graph 0 to 0.8078528493891209, graph 1 nohead lw 2 lc rgb 'blue'
set label 'UNDERWATER vs official API: 81% utilization to match' at 0.03, 1.1 tc rgb 'dark-red'
set label 'vs cheapest Pearl Research: impossible (494% needed)' at 0.03, 1.02 tc rgb 'dark-orange'
plot 'b200_glm53_se_utilization.dat' using 1:6 with filledcurves y1=0.3153 fs transparent solid 0.3 lc rgb 'red' notitle, \
     'b200_glm53_se_utilization.dat' using 1:2 with lines lw 3 lc rgb 'black' title 'our node at $37.12/hr', \
     0.3153 lw 2 lc rgb 'blue' title 'official Z.AI: $0.315/1M', \
     0.0516 lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest Pearl Research: $0.052/1M', \
     0.1843 lw 1.5 dt 3 lc rgb 'purple' title 'median Wafer: $0.184/1M'
