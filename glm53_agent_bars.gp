set terminal pngcairo size 1100,1210 enhanced
set output 'glm53_agent_bars.png'
set title 'glm53: $/hr at 97% cache hit — 145M in/hr, 748K out/hr'
set style data histograms
set style fill solid border -1
set xtics rotate by -45
set ylabel '$/hr'
set grid y
plot 'glm53_agent_bars.dat' using 2:xtic(1) lc variable
