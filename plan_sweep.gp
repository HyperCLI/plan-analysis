
set terminal pngcairo size 1000,650 enhanced
set output 'plan_sweep.png'
set title 'Kimi K3.1 Pro via OpenRouter vs plan prices (Pro = 250M TPD base)'
set xlabel 'fraction of daily token budget used (Pro TPD)'
set ylabel 'USD per month'
set grid
set key left top
plot 'plan_sweep.dat' using 1:2 with lines lw 2 title 'Moonshot official', \
     'plan_sweep.dat' using 1:3 with lines lw 1 dt 2 title 'cheapest endpoint (Relace)', \
     'plan_sweep.dat' using 1:4 with lines lw 1 dt 3 title 'median endpoint', \
     39 lw 2 lc rgb 'gray30' title 'Solo $39', \
     79 lw 2 lc rgb 'gray50' title 'Team $79', \
     149 lw 2 lc rgb 'red' title 'Pro $149'
