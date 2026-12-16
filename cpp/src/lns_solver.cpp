#include "ud2_core.hpp"

#include <cmath>
#include <numeric>
#include <queue>
#include <vector>

using namespace ud2;

int main(int argc, char** argv) {
    auto args = parse_cli(argc, argv);
    if (args.input.empty()) {
        std::cerr << "Missing --input\n";
        return 2;
    }
    Instance inst = Instance::load(args.input);
    auto t0 = std::chrono::steady_clock::now();
    auto elapsed = [&]() {
        return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    };

    std::mt19937_64 rng(args.seed + 0x94d049bb133111ebULL);
    std::vector<int> init_p;
    double init_budget = std::min(5.0, args.time_limit * 0.25);
    if (!construct_initial_periods(inst, init_p, rng, init_budget)) {
        write_meta_json(
            args.out_meta, "lns", inst.name, args.seed, 1, "TIMEOUT", false,
            inst.L, 0, false, SoftBreakdown{}, elapsed(), 0.0, 0.0, false, 0, 0, 0, {});
        return 0;
    }

    double ttff = elapsed();
    auto init_r = assign_all_rooms_hungarian(inst, init_p);
    UD2DeltaState st(inst);
    st.reset_from(init_p, init_r);

    int best_cost = st.total_soft_cost;
    std::vector<int> best_p = st.lec_p;
    std::vector<int> best_r = st.lec_r;
    std::vector<std::pair<double, int>> history;
    history.emplace_back(ttff, best_cost);

    // ALNS weights: 4 destroy x 3 repair
    constexpr int N_DESTROY = 4; // 0: worst_penalty, 1: curriculum_block, 2: day_block, 3: random
    constexpr int N_REPAIR = 3;  // 0: greedy_min_delta, 1: regret_2, 2: kempe_repair
    std::vector<double> d_weight(N_DESTROY, 1.0), d_score(N_DESTROY, 0.0);
    std::vector<int> d_used(N_DESTROY, 0);
    std::vector<double> r_weight(N_REPAIR, 1.0), r_score(N_REPAIR, 0.0);
    std::vector<int> r_used(N_REPAIR, 0);

    auto pick_weighted = [&](const std::vector<double>& w) -> int {
        double sum = std::accumulate(w.begin(), w.end(), 0.0);
        std::uniform_real_distribution<double> u(0.0, sum);
        double x = u(rng);
        double acc = 0.0;
        for (int i = 0; i < static_cast<int>(w.size()); ++i) {
            acc += w[i];
            if (x <= acc) return i;
        }
        return static_cast<int>(w.size()) - 1;
    };

    // Helper: best (p, r, delta) for placing unassigned lecture l
    auto best_two_placements = [&](int l, int& p1, int& r1, int& d1, int& d2) {
        d1 = std::numeric_limits<int>::max();
        d2 = std::numeric_limits<int>::max();
        p1 = -1;
        r1 = -1;
        for (int p = 0; p < inst.P; ++p) {
            if (!st.can_place_period(l, p)) continue;
            // Find best free room in period p
            int c = inst.lectures[l].course_idx;
            int loc_r = -1;
            int loc_room_score = std::numeric_limits<int>::max();
            for (int r = 0; r < inst.R; ++r) {
                if (st.room_p_lec[p * inst.R + r] != -1) continue;
                int ov = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                int stab = (st.course_distinct_rooms[c] > 0 && st.course_room_cnt[c * inst.R + r] == 0) ? 1 : 0;
                if (ov + stab < loc_room_score) {
                    loc_room_score = ov + stab;
                    loc_r = r;
                }
            }
            if (loc_r < 0) continue;
            int dl = st.delta_assign(l, p, loc_r);
            if (dl < d1) {
                d2 = d1;
                d1 = dl;
                p1 = p;
                r1 = loc_r;
            } else if (dl < d2) {
                d2 = dl;
            }
        }
    };

    // Kempe push helper to free a period for an unassigned lecture l
    auto kempe_insert = [&](int l) -> bool {
        int c = inst.lectures[l].course_idx;
        std::vector<int> p_order(inst.P);
        std::iota(p_order.begin(), p_order.end(), 0);
        std::shuffle(p_order.begin(), p_order.end(), rng);

        for (int p : p_order) {
            if (inst.is_unavail(c, p)) continue;
            // Find lectures in period p that conflict with c
            std::vector<int> blockers;
            int free_r = -1;
            for (int r = 0; r < inst.R; ++r) {
                int u = st.room_p_lec[p * inst.R + r];
                if (u < 0) {
                    if (free_r < 0) free_r = r;
                } else if (inst.courses_conflict(c, inst.lectures[u].course_idx) ||
                           inst.lectures[u].course_idx == c) {
                    blockers.push_back(u);
                }
            }
            if (blockers.empty() && free_r >= 0) {
                st.assign(l, p, free_r);
                return true;
            }
            if (blockers.size() == 1) {
                int b = blockers[0];
                int br = st.lec_r[b];
                // Try moving b to another period p2
                for (int p2 : p_order) {
                    if (p2 == p || !st.can_place_period(b, p2)) continue;
                    for (int r2 = 0; r2 < inst.R; ++r2) {
                        if (st.room_p_lec[p2 * inst.R + r2] == -1) {
                            st.apply_move(b, p2, r2);
                            st.assign(l, p, br);
                            return true;
                        }
                    }
                }
            }
        }
        return false;
    };

    long long iter = 0;
    std::uniform_real_distribution<double> frac_dist(0.10, 0.28);
    std::uniform_real_distribution<double> prob_dist(0.0, 1.0);
    const double start_temp = std::max(5.0, best_cost * 0.15);
    const double end_temp = 0.25;

    while (elapsed() < args.time_limit) {
        ++iter;
        double progress = std::min(1.0, elapsed() / std::max(0.01, args.time_limit));
        double temp = start_temp * std::pow(end_temp / start_temp, progress);

        std::vector<int> saved_p = st.lec_p;
        std::vector<int> saved_r = st.lec_r;
        int cur_cost = st.total_soft_cost;

        int d_op = pick_weighted(d_weight);
        int r_op = pick_weighted(r_weight);
        ++d_used[d_op];
        ++r_used[r_op];

        int k_remove = std::max(3, static_cast<int>(std::round(frac_dist(rng) * inst.L)));
        k_remove = std::min(k_remove, inst.L);
        std::vector<uint8_t> removed_flag(inst.L, 0);
        std::vector<int> removed;

        if (d_op == 0) {
            // worst_penalty: weight lectures by course soft penalty contribution
            std::vector<std::pair<double, int>> scores(inst.L);
            for (int l = 0; l < inst.L; ++l) {
                int c = inst.lectures[l].course_idx;
                int p = st.lec_p[l];
                int r = st.lec_r[l];
                double pen = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                if (st.course_distinct_rooms[c] > 1) pen += 2.0;
                if (st.course_days_present[c] < inst.courses[c].min_working_days) pen += 5.0;
                int d = p / inst.ppd;
                int s = p % inst.ppd;
                for (int q : inst.course_curricula[c]) {
                    int base = q * inst.P + d * inst.ppd;
                    bool left = (s > 0 && st.curr_dp_cnt[base + s - 1] > 0);
                    bool right = (s + 1 < inst.ppd && st.curr_dp_cnt[base + s + 1] > 0);
                    if (!left && !right) pen += 2.0;
                }
                std::uniform_real_distribution<double> u01(0.0, 2.0);
                scores[l] = {pen + u01(rng), l};
            }
            std::sort(scores.rbegin(), scores.rend());
            for (int i = 0; i < k_remove; ++i) {
                int l = scores[i].second;
                removed_flag[l] = 1;
                removed.push_back(l);
            }
        } else if (d_op == 1 && inst.Q > 0) {
            // curriculum_block
            std::uniform_int_distribution<int> q_dist(0, inst.Q - 1);
            int guard = 0;
            while (static_cast<int>(removed.size()) < k_remove && guard++ < 15) {
                int q = q_dist(rng);
                for (int c : inst.curricula[q]) {
                    for (int l : inst.course_lectures[c]) {
                        if (!removed_flag[l] && static_cast<int>(removed.size()) < k_remove) {
                            removed_flag[l] = 1;
                            removed.push_back(l);
                        }
                    }
                }
            }
        } else if (d_op == 2) {
            // day_block
            std::uniform_int_distribution<int> d_dist(0, inst.D - 1);
            int d1 = d_dist(rng);
            int d2 = (d1 + 1) % inst.D;
            std::vector<int> pool;
            for (int l = 0; l < inst.L; ++l) {
                int d = st.lec_p[l] / inst.ppd;
                if (d == d1 || d == d2) pool.push_back(l);
            }
            std::shuffle(pool.begin(), pool.end(), rng);
            for (int i = 0; i < std::min(k_remove, static_cast<int>(pool.size())); ++i) {
                removed_flag[pool[i]] = 1;
                removed.push_back(pool[i]);
            }
        }
        if (static_cast<int>(removed.size()) < k_remove) {
            // random fill
            std::vector<int> pool(inst.L);
            std::iota(pool.begin(), pool.end(), 0);
            std::shuffle(pool.begin(), pool.end(), rng);
            for (int l : pool) {
                if (!removed_flag[l]) {
                    removed_flag[l] = 1;
                    removed.push_back(l);
                    if (static_cast<int>(removed.size()) >= k_remove) break;
                }
            }
        }

        std::vector<uint8_t> touched_p(inst.P, 0);
        for (int l : removed) {
            touched_p[st.lec_p[l]] = 1;
            st.unassign(l);
        }

        // Repair
        bool repair_ok = true;
        if (r_op == 0 || r_op == 2) {
            // greedy_min_delta (with difficulty ordering)
            std::sort(removed.begin(), removed.end(), [&](int a, int b) {
                int ca = inst.lectures[a].course_idx;
                int cb = inst.lectures[b].course_idx;
                return inst.course_conflicts[ca].size() > inst.course_conflicts[cb].size();
            });
            for (int l : removed) {
                int p1, r1, d1, d2;
                best_two_placements(l, p1, r1, d1, d2);
                if (p1 >= 0) {
                    st.assign(l, p1, r1);
                    touched_p[p1] = 1;
                } else if (r_op == 2 && kempe_insert(l)) {
                    touched_p[st.lec_p[l]] = 1;
                } else {
                    repair_ok = false;
                    break;
                }
            }
        } else {
            // regret_2
            std::vector<int> rem = removed;
            while (!rem.empty()) {
                int best_idx = -1;
                int best_regret = -1;
                int best_p = -1, best_r = -1;
                for (int i = 0; i < static_cast<int>(rem.size()); ++i) {
                    int p1, r1, d1, d2;
                    best_two_placements(rem[i], p1, r1, d1, d2);
                    if (p1 < 0) {
                        best_idx = i;
                        best_p = -1;
                        break;
                    }
                    int reg = (d2 == std::numeric_limits<int>::max()) ? 1000000 : (d2 - d1);
                    if (reg > best_regret) {
                        best_regret = reg;
                        best_idx = i;
                        best_p = p1;
                        best_r = r1;
                    }
                }
                if (best_idx < 0 || best_p < 0) {
                    if (best_idx >= 0 && kempe_insert(rem[best_idx])) {
                        touched_p[st.lec_p[rem[best_idx]]] = 1;
                        rem.erase(rem.begin() + best_idx);
                        continue;
                    }
                    repair_ok = false;
                    break;
                }
                int l = rem[best_idx];
                st.assign(l, best_p, best_r);
                touched_p[best_p] = 1;
                rem.erase(rem.begin() + best_idx);
            }
        }

        if (repair_ok) {
            for (int p = 0; p < inst.P; ++p) {
                if (touched_p[p]) st.optimize_rooms_for_period(p);
            }
            int new_cost = st.total_soft_cost;
            int delta = new_cost - cur_cost;
            bool accept = false;
            if (new_cost < best_cost) {
                accept = true;
                best_cost = new_cost;
                best_p = st.lec_p;
                best_r = st.lec_r;
                history.emplace_back(elapsed(), best_cost);
                d_score[d_op] += 5.0;
                r_score[r_op] += 5.0;
            } else if (delta <= 0) {
                accept = true;
                d_score[d_op] += 2.0;
                r_score[r_op] += 2.0;
            } else if (prob_dist(rng) < std::exp(-static_cast<double>(delta) / std::max(0.05, temp))) {
                accept = true;
                d_score[d_op] += 0.5;
                r_score[r_op] += 0.5;
            }
            if (!accept) {
                st.reset_from(saved_p, saved_r);
            }
        } else {
            st.reset_from(saved_p, saved_r);
        }

        // Update ALNS adaptive weights every 50 iterations
        if (iter % 50 == 0) {
            for (int i = 0; i < N_DESTROY; ++i) {
                if (d_used[i] > 0) {
                    d_weight[i] = 0.7 * d_weight[i] + 0.3 * (d_score[i] / d_used[i] + 0.1);
                }
                d_score[i] = 0.0;
                d_used[i] = 0;
            }
            for (int i = 0; i < N_REPAIR; ++i) {
                if (r_used[i] > 0) {
                    r_weight[i] = 0.7 * r_weight[i] + 0.3 * (r_score[i] / r_used[i] + 0.1);
                }
                r_score[i] = 0.0;
                r_used[i] = 0;
            }
        }
    }

    double total_elapsed = elapsed();
    write_sol_file(args.out_sol, inst, best_p, best_r);
    UD2DeltaState ver(inst);
    ver.reset_from(best_p, best_r);
    int hv = ver.count_hard_violations();
    auto bd = ver.full_recompute_cost();

    write_meta_json(
        args.out_meta,
        "lns",
        inst.name,
        args.seed,
        1,
        hv == 0 ? "FEASIBLE" : "ERROR",
        hv == 0,
        hv,
        bd.total(),
        true,
        bd,
        total_elapsed,
        0.0,
        ttff,
        true,
        iter,
        0,
        0,
        history);
    return 0;
}
