set terminal pngcairo size 1100,1000 enhanced
set output 'plan_vs_openrouter.png'
set multiplot layout 2,1 title 'HyperCLI Solo/Team (glm53-flash): token cost vs plan price at 97% cache hit, 30-day month'
set xlabel 'fraction of plan TPD used per day'
set ylabel 'USD per month'
set grid
set key outside right top
set xrange [0:1.3]
set yrange [0:*]
set label 'UNDERWATER: serving cost above plan price' at 0.03, graph 0.92 tc rgb 'dark-red' font ',10'
plot 39 lw 2.5 lc rgb 'dark-red' title 'Solo plan $39', \
     'plan_solo.dat' using 1:6 with filledcurves y1=39 fs transparent solid 0.35 lc rgb 'red' notitle, \
     'plan_solo.dat' using 1:2 with lines lw 2 lc rgb 'blue' title 'official Z.ai API', \
     'plan_solo.dat' using 1:3 with lines lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest OR endpoint', \
     'plan_solo.dat' using 1:4 with lines lw 1.5 dt 3 lc rgb 'purple' title 'median OR endpoint', \
     'plan_solo.dat' using 1:5 with lines lw 3 lc rgb 'black' title 'our serving cost (Solo TPD)'

set label 'UNDERWATER: serving cost above plan price' at 0.03, graph 0.92 tc rgb 'dark-red' font ',10'
plot 79 lw 2.5 lc rgb 'dark-red' title 'Team plan $79', \
     'plan_team.dat' using 1:6 with filledcurves y1=79 fs transparent solid 0.35 lc rgb 'red' notitle, \
     'plan_team.dat' using 1:2 with lines lw 2 lc rgb 'blue' title 'official Z.ai API', \
     'plan_team.dat' using 1:3 with lines lw 2 dt 2 lc rgb 'dark-orange' title 'cheapest OR endpoint', \
     'plan_team.dat' using 1:4 with lines lw 1.5 dt 3 lc rgb 'purple' title 'median OR endpoint', \
     'plan_team.dat' using 1:5 with lines lw 3 lc rgb 'black' title 'our serving cost (Team TPD)'

unset multiplot
