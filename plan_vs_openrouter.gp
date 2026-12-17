
set terminal pngcairo size 1200,700 enhanced
set output 'plan_vs_openrouter.png'
set title 'HyperCLI monthly plans vs OpenRouter cost at 97% cache hit\n(173:1 in:out workload shape, 30-day month)'
set ylabel 'USD per month'
set style data histograms
set style fill solid border -1
set boxwidth 0.9
set key outside right top
set grid y
set xtics rotate by -45
plot 'plan_vs_openrouter.dat' using 2:xtic(1) title 'official API', \
     '' using 3 title 'cheapest OR endpoint', \
     '' using 4 title 'median OR endpoint', \
     '' using 5 title 'HyperCLI plan price' lc rgb 'red'
