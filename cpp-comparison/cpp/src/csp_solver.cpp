#include "ud2_core.hpp"

#include <cmath>
#include <numeric>
#include <vector>

using namespace ud2;

namespace {

inline int luby(int i) {
    // 1-indexed Luby sequence: 1, 1, 2, 1, 1, 2, 4, ...
    int k = 1;
    while (true) {
        int p = (1 << k) - 1;
        if (i == p) return 1 << (k - 1);
        if (i < p) return luby(i - (1 << (k - 1)) + 1);
        ++k;
    }
}

struct Edge {
    int u, v;
};

} // namespace

int main(int argc, char** argv) {
    auto args = parse_cli(argc, argv);
    if (args.input.empty()) {
        std::cerr << "Missing --input\n";
        return 2;
    }
    Instance inst = Instance::load(args.input);
    const std::string solver_name =
        (args.heuristic == "mrv_degree") ? "csp_period_mrv" : "dom_wdeg";

    auto t0 = std::chrono::steady_clock::now();
    auto elapsed = [&]() {
        return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    };

    const int L = inst.L;
    const int P = inst.P;
    const int R = inst.R;

    // Build sparse conflict graph over lectures (same course, shared teacher, shared curriculum)
    std::vector<Edge> edges;
    std::vector<std::vector<std::pair<int, int>>> adj(L); // l -> (neighbor_l, edge_id)
    for (int i = 0; i < L; ++i) {
        int ci = inst.lectures[i].course_idx;
        for (int j = i + 1; j < L; ++j) {
            int cj = inst.lectures[j].course_idx;
            if (inst.courses_conflict(ci, cj)) {
                int eid = static_cast<int>(edges.size());
                edges.push_back({i, j});
                adj[i].emplace_back(j, eid);
                adj[j].emplace_back(i, eid);
            }
        }
    }

    // Boussemart constraint weights: conflict edges + period capacity constraints
    std::vector<double> w_edge(edges.size(), 1.0);
    std::vector<double> w_cap(P, 1.0);

    std::mt19937_64 rng(args.seed + 0x9e3779b97f4a7c15ULL);

    bool has_best = false;
    int best_cost = std::numeric_limits<int>::max();
    SoftBreakdown best_bd;
    std::vector<int> best_periods(L, -1);
    std::vector<int> best_rooms(L, -1);
    double ttff = 0.0;
    long long total_nodes = 0;
    long long total_backtracks = 0;
    long long restarts = 0;
    std::vector<std::pair<double, int>> history;
    bool proven_unsat = false;

    const bool use_dom_wdeg = (args.heuristic != "mrv_degree");
    const long long base_unit = std::max(512LL, static_cast<long long>(L) * 8LL);

    for (int run_idx = 1; elapsed() < args.time_limit; ++run_idx) {
        long long bt_limit = use_dom_wdeg ? (base_unit * luby(run_idx)) : std::numeric_limits<long long>::max();
        if (args.stop_first && !use_dom_wdeg) {
            bt_limit = std::numeric_limits<long long>::max();
        }
        long long run_bt = 0;
        bool aborted_by_limit = false;

        std::vector<uint64_t> dom(L);
        for (int l = 0; l < L; ++l) {
            dom[l] = inst.course_avail_mask[inst.lectures[l].course_idx];
        }
        std::vector<int> assign(L, -1);
        std::vector<int> p_cnt(P, 0);
        std::vector<int> c_day_cnt(inst.C * inst.D, 0);
        std::vector<int> c_days_present(inst.C, 0);
        std::vector<int> q_dp_cnt(inst.Q * P, 0);
        std::vector<uint8_t> unassigned(L, 1);
        int remaining = L;

        auto select_var = [&]() -> int {
            int best_v = -1;
            if (!use_dom_wdeg) {
                int best_sz = 10000;
                int best_deg = -1;
                for (int v = 0; v < L; ++v) {
                    if (!unassigned[v]) continue;
                    int sz = __builtin_popcountll(dom[v]);
                    if (sz == 0) return v;
                    if (sz < best_sz) {
                        best_sz = sz;
                        best_v = v;
                        best_deg = -1;
                    } else if (sz == best_sz) {
                        if (best_deg < 0) {
                            best_deg = 0;
                            for (const auto& [u, eid] : adj[best_v]) best_deg += unassigned[u];
                        }
                        int d = 0;
                        for (const auto& [u, eid] : adj[v]) d += unassigned[u];
                        if (d > best_deg) {
                            best_deg = d;
                            best_v = v;
                        }
                    }
                }
            } else {
                double best_ratio = 1e30;
                for (int v = 0; v < L; ++v) {
                    if (!unassigned[v]) continue;
                    int sz = __builtin_popcountll(dom[v]);
                    if (sz <= 1) return v; // Always propagate empty or unit domains immediately
                    double wdeg = 0.0;
                    for (const auto& [u, eid] : adj[v]) {
                        if (unassigned[u]) wdeg += w_edge[eid];
                    }
                    double ratio = static_cast<double>(sz) / std::max(1.0, wdeg);
                    if (ratio < best_ratio - 1e-12) {
                        best_ratio = ratio;
                        best_v = v;
                    }
                }
            }
            return best_v;
        };

        auto dfs = [&](auto& self) -> bool {
            if (remaining == 0) return true;
            if (run_bt >= bt_limit || elapsed() >= args.time_limit) {
                aborted_by_limit = true;
                return false;
            }

            int v = select_var();
            if (v < 0 || dom[v] == 0) {
                ++total_backtracks;
                ++run_bt;
                return false;
            }

            int c = inst.lectures[v].course_idx;
            int ord = inst.lectures[v].order_in_course;
            int lo_p = 0, hi_p = P - 1;
            if (ord > 0) {
                int prev_l = inst.course_lectures[c][ord - 1];
                if (assign[prev_l] >= 0) lo_p = assign[prev_l] + 1;
            }
            if (ord + 1 < inst.courses[c].num_lectures) {
                int next_l = inst.course_lectures[c][ord + 1];
                if (assign[next_l] >= 0) hi_p = assign[next_l] - 1;
            }

            std::vector<std::pair<double, int>> scored_vals;
            uint64_t mask = dom[v];
            for (int p = lo_p; p <= hi_p; ++p) {
                if (!((mask >> p) & 1ULL)) continue;
                double val_score = 0.0;
                if (!use_dom_wdeg || !has_best) {
                    // Feasibility-first: balance period load to avoid capacity bottlenecks
                    val_score = static_cast<double>(p_cnt[p]) + 0.1 * w_cap[p];
                    if (use_dom_wdeg && run_idx > 1) {
                        std::uniform_real_distribution<double> jitter(0.0, 2.0);
                        val_score += jitter(rng);
                    }
                } else {
                    int d = p / inst.ppd;
                    int s = p % inst.ppd;
                    // Anytime optimization phase: bias toward soft constraints + jitter
                    if (c_day_cnt[c * inst.D + d] == 0 && c_days_present[c] < inst.courses[c].min_working_days) {
                        val_score -= 5.0;
                    }
                    int adj_hits = 0;
                    for (int q : inst.course_curricula[c]) {
                        int base = q * P + d * inst.ppd;
                        if ((s > 0 && q_dp_cnt[base + s - 1] > 0) ||
                            (s + 1 < inst.ppd && q_dp_cnt[base + s + 1] > 0)) {
                            ++adj_hits;
                        }
                    }
                    val_score -= 2.0 * adj_hits;
                    val_score += 0.25 * w_cap[p] + 0.15 * p_cnt[p];
                    std::uniform_real_distribution<double> jitter(0.0, 2.0);
                    val_score += jitter(rng);
                }
                scored_vals.emplace_back(val_score, p);
            }
            std::sort(scored_vals.begin(), scored_vals.end());

            unassigned[v] = 0;
            --remaining;

            for (const auto& [sc, p] : scored_vals) {
                ++total_nodes;
                assign[v] = p;
                ++p_cnt[p];
                int d = p / inst.ppd;
                if (c_day_cnt[c * inst.D + d]++ == 0) ++c_days_present[c];
                for (int q : inst.course_curricula[c]) ++q_dp_cnt[q * P + p];

                std::vector<std::pair<int, uint64_t>> saved;
                bool ok = true;
                uint64_t clear_bit = ~(uint64_t(1) << p);

                // Forward check exact same-course lecture ordering symmetry:
                // order u < ord => period(u) <= p - (ord - u_ord)
                // order u > ord => period(u) >= p + (u_ord - ord)
                for (int u : inst.course_lectures[c]) {
                    if (u == v || !unassigned[u]) continue;
                    int u_ord = inst.lectures[u].order_in_course;
                    uint64_t allowed = 0;
                    if (u_ord < ord) {
                        int max_u = p - (ord - u_ord);
                        if (max_u >= 0) allowed = (max_u >= 63) ? ~uint64_t(0) : ((uint64_t(1) << (max_u + 1)) - 1ULL);
                    } else {
                        int min_u = p + (u_ord - ord);
                        if (min_u < P) allowed = (~uint64_t(0)) << min_u;
                    }
                    uint64_t next_d = dom[u] & allowed;
                    if (next_d != dom[u]) {
                        saved.emplace_back(u, dom[u]);
                        dom[u] = next_d;
                        if (next_d == 0) {
                            // Find edge (v, u) or mark fail
                            ok = false;
                            break;
                        }
                    }
                }

                // Forward check conflict edges
                if (ok) {
                    for (const auto& [u, eid] : adj[v]) {
                        if (!unassigned[u]) continue;
                        if ((dom[u] >> p) & 1ULL) {
                            saved.emplace_back(u, dom[u]);
                            dom[u] &= clear_bit;
                            if (dom[u] == 0) {
                                w_edge[eid] += 1.0;
                                ok = false;
                                break;
                            }
                        }
                    }
                }

                // Forward check period capacity global constraint (count[p] <= R)
                if (ok && p_cnt[p] == R) {
                    for (int u = 0; u < L; ++u) {
                        if (!unassigned[u]) continue;
                        if ((dom[u] >> p) & 1ULL) {
                            saved.emplace_back(u, dom[u]);
                            dom[u] &= clear_bit;
                            if (dom[u] == 0) {
                                w_cap[p] += 1.0;
                                ok = false;
                                break;
                            }
                        }
                    }
                }

                if (ok && self(self)) {
                    return true;
                }

                for (auto it = saved.rbegin(); it != saved.rend(); ++it) {
                    dom[it->first] = it->second;
                }
                for (int q : inst.course_curricula[c]) --q_dp_cnt[q * P + p];
                if (--c_day_cnt[c * inst.D + d] == 0) --c_days_present[c];
                --p_cnt[p];
                assign[v] = -1;

                if (aborted_by_limit) break;
            }

            ++remaining;
            unassigned[v] = 1;
            ++total_backtracks;
            ++run_bt;
            return false;
        };

        bool solved = dfs(dfs);
        if (solved) {
            double now = elapsed();
            if (!has_best) ttff = now;
            auto rooms = assign_all_rooms_hungarian(inst, assign);
            UD2DeltaState st(inst);
            st.reset_from(assign, rooms);
            auto bd = st.full_recompute_cost();
            int cost = bd.total();
            if (!has_best || cost < best_cost) {
                has_best = true;
                best_cost = cost;
                best_bd = bd;
                best_periods = std::move(assign);
                best_rooms = std::move(rooms);
                history.emplace_back(now, best_cost);
            }
            if (args.stop_first || !use_dom_wdeg) {
                break; // csp_period_mrv or stop-first mode finishes once feasible
            }
            ++restarts;
        } else {
            if (!aborted_by_limit) {
                // Exhausted entire search tree with zero feasible solutions -> proven UNSAT!
                proven_unsat = true;
                break;
            }
            ++restarts;
        }
    }

    double total_elapsed = elapsed();
    std::string status = "TIMEOUT";
    if (has_best) {
        status = "FEASIBLE";
        write_sol_file(args.out_sol, inst, best_periods, best_rooms);
    } else if (proven_unsat) {
        status = "UNSAT";
    }

    int hv = 0;
    if (has_best) {
        UD2DeltaState check(inst);
        check.reset_from(best_periods, best_rooms);
        hv = check.count_hard_violations();
    } else {
        hv = inst.L;
    }

    write_meta_json(
        args.out_meta,
        solver_name,
        inst.name,
        args.seed,
        1,
        status,
        has_best && hv == 0,
        hv,
        best_cost,
        has_best,
        best_bd,
        total_elapsed,
        0.0,
        ttff,
        has_best,
        total_nodes,
        total_backtracks,
        restarts,
        history);
    return 0;
}
