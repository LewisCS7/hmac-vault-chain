. "$HOME/.profile"
cd "$(dirname "$0")/../.."   # dossier caliper/
for i in 1 2 3; do
  echo "START r$i $(date +%T)" >> results/rep/progress.txt
  ./run.sh benchmarks/bench.yaml bench-r$i.html > results/rep/bench-r$i.log 2>&1
  echo "END r$i exit=$? $(date +%T)" >> results/rep/progress.txt
  [ $i -lt 3 ] && sleep 30
done
echo "ALL DONE" >> results/rep/progress.txt
