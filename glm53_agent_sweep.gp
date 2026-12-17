set terminal pngcairo size 1000,600 enhanced
set output 'glm53_agent_sweep.png'
set title 'glm53: API cost vs their cache hit rate — 145M in/hr, 748K out/hr'
set xlabel 'API provider cache hit rate'
set ylabel '$/hr'
set grid
set key left top
plot 'glm53_agent_sweep.dat' using 1:2 with lines lw 2 title 'official API (1.4/0.26/4.4)', \
     'glm53_agent_sweep.dat' using 1:3 with lines lw 1 dt 2 title 'cheapest reseller', \
     'glm53_agent_sweep.dat' using 1:4 with lines lw 1 dt 3 title 'median reseller', \
     'glm53_agent_sweep.dat' using 1:5 with lines lw 3 lc rgb 'red' title 'our node (37.12/hr)'
