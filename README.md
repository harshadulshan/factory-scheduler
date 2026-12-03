<div align="center">

<img src="docs/hero.svg" alt="Animation: a fictional garment factory's 24 orders on 11 machines over the working days, booked by hand (7 orders late) and planned (1 late)" width="100%">

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-app-FF4B4B?logo=streamlit&logoColor=white)
![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4)
![Taillard](https://img.shields.io/badge/Taillard%20120-0.31%25%20above%20best-8957e5)
![Checks](https://img.shields.io/badge/mutation%20test-25%2F25%20bugs%20caught-2EA44F)
![License](https://img.shields.io/badge/license-MIT-blue)

<img src="docs/scoreboard.svg" alt="Results at a glance: 0.313% above the best known on Taillard's 120 flow shop problems (published iterated greedy 0.564%); 1 late orders against 7 booked by hand on the demo factory; job shop 4.99% above best known on 162 problems; 25 of 25 planted bugs caught" width="100%">

</div>

## 🎯 The problem

In many workshops the plan lives on a whiteboard or in a spreadsheet: orders are taken by due date and each job
goes on the first free machine. It works until the factory is busy. Then orders queue behind each other at the
bottleneck, some finish late while machines elsewhere stand idle, and a rush order or a broken machine means
re-planning everything by hand.

**Factory Scheduler** takes the orders (product, quantity, due date, priority), the route of each product through
the work centres and how many machines each has, and works out **which machine does each step, and when**, inside
the working hours, so that orders finish on time. When something changes it plans again from that moment, leaving
the jobs that already started where they are.

## ✨ What it does

| Tab | What you get |
|---|---|
| 📅 **Plan** | demo factory or your Excel workbook; working hours and days; aim (on time first, or everything done soonest); the plan as an animated Gantt chart (by machine or by order, coloured by customer or on time / late); late orders and the time they are late, against booking by hand; a work list per machine (PDF) and the plan in Excel |
| ⚡ **What if** | a rush order comes in, or a machine breaks down: started jobs stay, the rest is planned again; what moved |
| 🧪 **Benchmark** | Taillard's 120 flow shop problems against published results; 162 job shop problems against the best known |
| ℹ️ **How it works** | the method and its limits in plain words |

## 📸 The app

<img src="docs/screenshots/00_overview.png" alt="The plan for the fictional garment factory: late orders, time late, all done by, the busiest machine, booking by hand, and the Gantt chart by machine" width="100%">

| **The plan as it runs** | **Each order against its due date** |
|:---:|:---:|
| ![The Gantt chart part-way through, with a job's details on hover](docs/screenshots/01_running.png) | ![Rows by order, coloured on time or late, with due-date marks](docs/screenshots/02_orders_view.png) |
| **Booked by hand: 7 orders late** | **A machine breaks down** |
| ![The same orders booked by hand by due date](docs/screenshots/03_by_hand.png) | ![Re-planned after a sewing line breaks down, with what moved](docs/screenshots/05_breakdown.png) |
| **Orders and downloads** | **Benchmark** |
| ![Every order with its finish and status, and the downloads](docs/screenshots/04_orders.png) | ![The benchmark tab](docs/screenshots/06_benchmark.png) |

The search is randomised and stops when its time is up, so runs differ a little: in six 10-second runs on the demo the planner left 0 to 2 orders late (usually 1, under an hour late in total). Booked by hand, 7 orders are late by 2.4 working days in total, and everything is done 0.6 working days later.

**Work lists to print:** a cover with the numbers and the whole plan, the orders, then one page per machine with its
jobs in order, start and finish times.

<img src="docs/screenshots/07_pdf.png" alt="The PDF: cover page with the Gantt chart, and a machine's work list" width="100%">

## 🧪 Benchmark

<img src="docs/benchmark.svg" alt="Grouped bars per Taillard size group, % above best known: 20x5: published iterated greedy 0.045, with tie-breaking 0.076, this app 0.0; 20x10: published iterated greedy 0.055, with tie-breaking 0.104, this app 0.0; 20x20: published iterated greedy 0.092, with tie-breaking 0.114, this app 0.01; 50x5: published iterated greedy 0.007, with tie-breaking 0.017, this app 0.0; 50x10: published iterated greedy 0.724, with tie-breaking 0.566, this app 0.285; 50x20: published iterated greedy 1.199, with tie-breaking 1.134, this app 0.599; 100x5: published iterated greedy 0.005, with tie-breaking 0.014, this app 0.0; 100x10: published iterated greedy 0.274, with tie-breaking 0.226, this app 0.054; 100x20: published iterated greedy 1.624, with tie-breaking 1.346, this app 1.322; 200x10: published iterated greedy 0.317, with tie-breaking 0.155, this app 0.039; 200x20: published iterated greedy 1.656, with tie-breaking 1.239, this app 1.04; 500x20: published iterated greedy 0.767, with tie-breaking 0.542, this app 0.408. Averages: this app 0.313%, published 0.564%." width="100%">

**Same route for every order (flow shop).** Taillard's 120 problems (1993; 20 to 500 orders on 5 to 20 machines),
generated here from his published seeds and checked against his files, and measured as the % above the best known
finish time (his list of 3 June 2026). The time limit is the one used in the literature, n × m/2 × 30 ms per problem
(1.5 s for 20 × 5, 150 s for 500 × 20). Published results: Fernandez-Viagas & Framinan (2014).

| | 20 × 5 … 200 × 10 (8 groups, bounds unchanged since 2014) | 50 × 20, 100 × 20, 200 × 20, 500 × 20 | All 120 |
|---|---:|---:|---:|
| NEH, the classic rule (published) | 2.679% | 4.617% | 3.325% |
| NEH (this code) | 2.679% | 4.798% | 3.385% |
| Iterated greedy, Ruiz & Stützle 2007 (published) | 0.190% | 1.312% | 0.564% |
| … with the tie-breaking of Fernandez-Viagas & Framinan (published) | 0.159% | 1.065% | 0.461% |
| **This app (iterated greedy)** | **0.049%** | **0.842%** | **0.313%** |

On the eight groups where the best known values have not changed since 2014, this code's NEH gives exactly the published numbers (2.679% against 2.679%), so the comparison there is like for like: the iterated greedy here is 0.049% above the best known, the published one 0.190% (0.159% with the better tie-breaking). On the four hardest groups better schedules have been found since 2014, which by itself adds about 0.18 points to every method's figure (NEH there: 4.798% today, 4.617% published); even so the app is at 0.842% against the published 1.312%. The best known value was reached on 57 of 120 problems; all 240 schedules (NEH and iterated greedy) passed the step-by-step check. The published runs used a 2010 computer (Core i7-930, C#); this one ran on a 2-core cloud machine, two problems at a time, so part of the gain is the newer hardware.

**Different routes (job shop).** 162 classic problems (Fisher & Thompson, Lawrence, Adams–Balas–Zawack,
Applegate–Cook, Storer–Wu–Vaccari, Yamada–Nakano, Taillard), solved with the app's full model (a short sequence
search, then CP-SAT) in 30 s each on 2 cores, against the best known makespans:

| Set | Problems | % above best known | Best known reached | Proved optimal |
|---|---:|---:|---:|---:|
| Fisher & Thompson (ft) | 3 | 0.00% | 3 | 2 |
| Lawrence (la) | 40 | 0.15% | 35 | 33 |
| Adams, Balas & Zawack (abz) | 5 | 1.85% | 2 | 2 |
| Applegate & Cook (orb) | 10 | 0.03% | 9 | 7 |
| Storer, Wu & Vaccari (swv) | 20 | 4.55% | 3 | 3 |
| Yamada & Nakano (yn) | 4 | 4.35% | 0 | 0 |
| Taillard (ta) | 80 | 8.55% | 5 | 0 |
| **All** | **162** | **4.99%** | **57** | **47** |

Every schedule passed the step-by-step check (0 invalid). With 30 s per problem the small and medium sets are solved to or very near the best known (Fisher & Thompson, Lawrence and Applegate & Cook within 0.2%). Quality falls with size: Taillard's 15 × 15 problems end 0.5% above the best known, the 30 × 20 ones 9.6%, and the 50 × 20 and 100 × 20 ones (1,000 to 2,000 steps) 17% and 21%. The best known values there come from long runs of specialised methods; CP-SAT needs more time and cores for problems that size. The demo factory (114 steps) is well inside the range where it does well; for plans with thousands of steps, give it more time.

## 🧠 How it works

<img src="docs/pipeline.svg" alt="How a plan is made: orders and routes, a good sequence by iterated greedy, the exact CP-SAT model, checks, what-ifs, and the Gantt chart, work lists and Excel" width="100%">

| Step | In plain words |
|---|---|
| **Booking** | Orders are booked one after the other: each step goes into the earliest gap on the machine of its work centre where it finishes soonest, after the order's previous step, around downtime and jobs already running. |
| **A good sequence** | Iterated greedy (Ruiz & Stützle 2007) searches the booking order: take a few orders out, put each back where the plan scores best, move single orders while that helps, repeat. For pure flow shops it runs with Taillard's acceleration, compiled with numba. |
| **The exact model** | Google OR-Tools CP-SAT starts from that plan: every step a block of time on one machine, steps in route order, one job per machine at a time; afterwards every step is moved as early as it can go. |
| **What counts** | "On time first": lateness weighted by priority (rush 9×, high 3×), then the finish of everything. "Finish soonest": the other way round. |
| **What if** | From a chosen moment, jobs that started stay put (one running on a machine that breaks down starts again after the repair) and the rest is planned again. |
| **By hand** | A planning board: orders taken as listed or by due date (whichever is better), each step on the first free slot. |

## 🚀 Quick start

```bash
git clone https://github.com/harshadulshan/factory-scheduler.git
cd factory-scheduler
pip install -r requirements.txt
streamlit run app.py
```

The demo (a fictional garment factory with 24 orders) plans itself. For your own factory, fill in
[`sample_data/factory_template.xlsx`](sample_data/factory_template.xlsx): Orders, Routes, Work centres and Settings.
The first plan on a computer takes about 20 s more while the engine compiles.

## ✅ Verified

```bash
python tests/verify_engine.py       # 53 checks: checker, flow shop, booking, CP-SAT, what-if, calendar, files
python tests/verify_app.py          # 23 checks: clicks through the app with the demo factory
python tests/mutation_test.py       # 25 planted bugs, each must be caught
python benchmarks/run_flowshop.py   # Taillard's 120 (instances made from the published seeds)
python benchmarks/run_jobshop.py    # 162 job shop problems (downloaded on first use, checked by SHA-256)
```

- **Step by step:** every step once, on a machine of its work centre, for its full time, in route order, after the
  order's release; no machine doing two things at once or working while down; started jobs unchanged.
- **Reproduced:** NEH gives the published results to the third decimal wherever the best known values have not
  changed since 2014.
- **Mutation test:** 25 bugs planted one at a time (a machine booked twice, steps out of order, downtime
  ignored, started jobs moved, the calendar off at closing time, a lenient checker, ...). All caught.

## 📚 Sources

- É. Taillard (1993). Benchmarks for basic scheduling problems. *European Journal of Operational Research* 64(2);
  best known bounds: [flow shop](https://mistic.iict-heig-vd.ch/taillard/problemes.dir/ordonnancement.dir/flowshop.dir/best_lb_up.txt),
  [job shop](https://mistic.iict-heig-vd.ch/taillard/problemes.dir/ordonnancement.dir/jobshop.dir/best_lb_up.txt).
- R. Ruiz, T. Stützle (2007). A simple and effective iterated greedy algorithm for the permutation flowshop
  scheduling problem. *European Journal of Operational Research* 177(3).
- V. Fernandez-Viagas, J. M. Framinan (2014). On insertion tie-breaking rules in heuristics for the permutation
  flowshop scheduling problem. *Computers & Operations Research* 45. [Preprint](https://core.ac.uk/download/322845068.pdf)
- M. Nawaz, E. E. Enscore, I. Ham (1983). A heuristic algorithm for the m-machine, n-job flow-shop sequencing
  problem. *Omega* 11(1).
- Job shop problems: [JSPLIB](https://github.com/tamy0612/JSPLIB); solver: [Google OR-Tools CP-SAT](https://developers.google.com/optimization).

## 📄 License

MIT. The demo company, buyers and orders are fictional.
