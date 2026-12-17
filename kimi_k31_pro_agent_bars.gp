set terminal pngcairo size 1100,5324 enhanced
set output 'kimi_k31_pro_agent_bars.png'
set title 'kimi_k31_pro: $/hr at 97% cache hit — 145M in/hr, 748K out/hr'
set style data histograms
set style fill solid border -1
set xtics rotate by -45
set ylabel '$/hr'
set grid y
plot 'kimi_k31_pro_agent_bars.dat' using 2:xtic(1) lc variable
