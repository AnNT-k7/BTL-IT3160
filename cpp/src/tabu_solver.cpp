#include "ud2_core.hpp"

#include <cmath>
#include <queue>
#include <vector>

using namespace ud2;

namespace {

int run_selftest(const std::string& input_path) {
    Instance inst = Instance::load(input_path);
    std::mt19937_64 rng(42);
    std::vector<int> periods;
    if (!construct_initial_periods(inst, periods, rng, 5.0)) {
        std::cerr << "SELFTEST FAIL: could not construct initial periods\n";
        return 1;
    }
    auto rooms = assign_all_rooms_hungarian(inst, periods);
    UD2DeltaState st(inst);
    st.reset_from(periods, rooms);

    auto check_sync = [&](int step, const char* op) {
        auto bd = st.full_recompute_cost();
        if (st.room_cap_cost != bd.room_capacity ||
            st.min_days_cost != bd.min_working_days ||
            st.curr_comp_cost != bd.curriculum_compactness ||
            st.room_stab_cost != bd.room_stability ||
            st.total_soft_cost != bd.total() ||
            st.count_hard_violations() != 0) {
            std::cerr << "SELFTEST MISMATCH at step " << step << " (" << op << "): "
                      << "inc=(" << st.room_cap_cost << "," << st.min_days_cost << ","
                      << st.curr_comp_cost << "," << st.room_stab_cost << ")=" << st.total_soft_cost
                      << " vs full=(" << bd.room_capacity << "," << bd.min_working_days << ","
                      << bd.curriculum_compactness << "," << bd.room_stability << ")=" << bd.total()
                      << " hard=" << st.count_hard_violations() << "\n";
            return false;
        }
        return true;
    };

    if (!check_sync(0, "init")) return 1;

    std::uniform_int_distribution<int> lec_dist(0, inst.L - 1);
    std::uniform_int_distribution<int> per_dist(0, inst.P - 1);
    std::uniform_int_distribution<int> room_dist(0, inst.R - 1);
    std::uniform_int_distribution<int> op_dist(0, 3);

    int applied = 0;
    for (int step = 1; step <= 10000; ++step) {
        int op = op_dist(rng);
        if (op == 0) {
            // LectureMove
            int l = lec_dist(rng);
            int np = per_dist(rng);
            int nr = room_dist(rng);
            if ((np != st.lec_p[l] && st.can_place(l, np, nr)) ||
                (np == st.lec_p[l] && nr != st.lec_r[l] && st.room_p_lec[np * inst.R + nr] == -1)) {
                int pred = st.delta_move(l, np, nr);
                int before = st.total_soft_cost;
                st.apply_move(l, np, nr);
                if (st.total_soft_cost - before != pred) {
                    std::cerr << "SELFTEST delta_move mismatch at step " << step
                              << ": pred=" << pred << " actual=" << (st.total_soft_cost - before) << "\n";
                    return 1;
                }
                if (!check_sync(step, "LectureMove")) return 1;
                ++applied;
            }
        } else if (op == 1) {
            // RoomMove
            int l = lec_dist(rng);
            int p = st.lec_p[l];
            int nr = room_dist(rng);
            if (nr != st.lec_r[l] && st.room_p_lec[p * inst.R + nr] == -1) {
                int pred = st.delta_move(l, p, nr);
                int before = st.total_soft_cost;
                st.apply_move(l, p, nr);
                if (st.total_soft_cost - before != pred) {
                    std::cerr << "SELFTEST delta_room mismatch at step " << step << "\n";
                    return 1;
                }
                if (!check_sync(step, "RoomMove")) return 1;
                ++applied;
            }
        } else if (op == 2) {
            // LectureSwap
            int l1 = lec_dist(rng);
            int l2 = lec_dist(rng);
            if (l1 != l2 && st.lec_p[l1] != st.lec_p[l2]) {
                int p1 = st.lec_p[l1], r1 = st.lec_r[l1];
                int p2 = st.lec_p[l2], r2 = st.lec_r[l2];
                st.unassign(l1);
                st.unassign(l2);
                bool ok = st.can_place(l1, p2, r2) && st.can_place(l2, p1, r1);
                st.assign(l1, p1, r1);
                st.assign(l2, p2, r2);
                if (ok) {
                    int pred = st.delta_swap(l1, l2);
                    int before = st.total_soft_cost;
                    st.apply_swap(l1, l2);
                    if (st.total_soft_cost - before != pred) {
                        std::cerr << "SELFTEST delta_swap mismatch at step " << step << "\n";
                        return 1;
                    }
                    if (!check_sync(step, "LectureSwap")) return 1;
                    ++applied;
                }
            }
        } else {
            // KempeChainMove
            int l = lec_dist(rng);
            int p1 = st.lec_p[l];
            int p2 = per_dist(rng);
            if (p1 != p2) {
                std::vector<int> p1_lecs, p2_lecs;
                for (int r = 0; r < inst.R; ++r) {
                    if (st.room_p_lec[p1 * inst.R + r] >= 0) p1_lecs.push_back(st.room_p_lec[p1 * inst.R + r]);
                    if (st.room_p_lec[p2 * inst.R + r] >= 0) p2_lecs.push_back(st.room_p_lec[p2 * inst.R + r]);
                }
                std::vector<uint8_t> in1(inst.L, 0), in2(inst.L, 0);
                std::vector<int> side1, side2;
                std::queue<std::pair<int, int>> q;
                in1[l] = 1;
                side1.push_back(l);
                q.push({l, 1});
                bool valid = true;
                while (!q.empty() && valid) {
                    auto [u, s] = q.front();
                    q.pop();
                    int cu = inst.lectures[u].course_idx;
                    if (s == 1) {
                        if (inst.is_unavail(cu, p2)) { valid = false; break; }
                        for (int v : p2_lecs) {
                            if (!in2[v] && inst.courses_conflict(cu, inst.lectures[v].course_idx)) {
                                in2[v] = 1;
                                side2.push_back(v);
                                q.push({v, 2});
                            }
                        }
                    } else {
                        if (inst.is_unavail(cu, p1)) { valid = false; break; }
                        for (int v : p1_lecs) {
                            if (!in1[v] && inst.courses_conflict(cu, inst.lectures[v].course_idx)) {
                                in1[v] = 1;
                                side1.push_back(v);
                                q.push({v, 1});
                            }
                        }
                    }
                }
                int new_c1 = static_cast<int>(p1_lecs.size()) - static_cast<int>(side1.size()) + static_cast<int>(side2.size());
                int new_c2 = static_cast<int>(p2_lecs.size()) - static_cast<int>(side2.size()) + static_cast<int>(side1.size());
                if (valid && new_c1 <= inst.R && new_c2 <= inst.R) {
                    for (int u : p1_lecs) st.unassign(u);
                    for (int v : p2_lecs) st.unassign(v);
                    std::vector<int> np1, np2;
                    for (int u : p1_lecs) (in1[u] ? np2 : np1).push_back(u);
                    for (int v : p2_lecs) (in2[v] ? np1 : np2).push_back(v);
                    auto place_hungarian = [&](int p, const std::vector<int>& lecs) {
                        int m = static_cast<int>(lecs.size());
                        if (m == 0) return;
                        std::vector<int> cost(m * inst.R, 0);
                        for (int i = 0; i < m; ++i) {
                            int c = inst.lectures[lecs[i]].course_idx;
                            for (int r = 0; r < inst.R; ++r) {
                                int ov = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                                int stab = (st.course_distinct_rooms[c] > 0 && st.course_room_cnt[c * inst.R + r] == 0) ? 1 : 0;
                                cost[i * inst.R + r] = ov + stab;
                            }
                        }
                        auto chosen = hungarian_min_cost(m, inst.R, cost);
                        for (int i = 0; i < m; ++i) st.assign(lecs[i], p, chosen[i]);
                    };
                    place_hungarian(p1, np1);
                    place_hungarian(p2, np2);
                    if (!check_sync(step, "KempeChain")) return 1;
                    ++applied;
                }
            }
        }
    }
    std::cout << "SELFTEST PASSED: 10000 iterations (" << applied << " applied moves), 0 mismatches.\n";
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    auto args = parse_cli(argc, argv);
    if (args.input.empty()) {
        std::cerr << "Missing --input\n";
        return 2;
    }
    if (args.selftest) {
        return run_selftest(args.input);
    }

    Instance inst = Instance::load(args.input);
    auto t0 = std::chrono::steady_clock::now();
    auto elapsed = [&]() {
        return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    };

    std::mt19937_64 rng(args.seed + 0x517cc1b727220a95ULL);
    std::vector<int> init_p;
    double init_budget = std::min(5.0, args.time_limit * 0.25);
    if (!construct_initial_periods(inst, init_p, rng, init_budget)) {
        write_meta_json(
            args.out_meta, "tabu", inst.name, args.seed, 1, "TIMEOUT", false,
            inst.L, 0, false, SoftBreakdown{}, elapsed(), 0.0, 0.0, false, 0, 0, 0, {});
        return 0;
    }

    double ttff = elapsed();
    auto init_r = assign_all_rooms_hungarian(inst, init_p);
    UD2DeltaState st(inst);
    st.reset_from(init_p, init_r);

    int best_cost = st.total_soft_cost;
    SoftBreakdown best_bd = st.full_recompute_cost();
    std::vector<int> best_p = st.lec_p;
    std::vector<int> best_r = st.lec_r;
    std::vector<std::pair<double, int>> history;
    history.emplace_back(ttff, best_cost);

    // Tabu table: course x period -> iteration until forbidden
    std::vector<long long> tabu_until(inst.C * inst.P, -1);
    const int base_tenure = std::max(5, std::min(25, inst.L / 10));
    const int tenure_span = 10;

    long long iter = 0;
    long long last_improve_iter = 0;
    const long long stagnation_limit = std::max(1500LL, static_cast<long long>(inst.L) * 15LL);

    std::uniform_int_distribution<int> lec_dist(0, inst.L - 1);
    std::uniform_int_distribution<int> per_dist(0, inst.P - 1);
    std::uniform_int_distribution<int> tenure_dist(0, tenure_span);

    // Precompute lecture-pair incompatibility lookup via course_conflicts
    auto try_kempe = [&](int l, int p2, bool apply_best, int& out_delta) -> bool {
        int p1 = st.lec_p[l];
        if (p1 == p2) return false;
        std::vector<int> p1_lecs, p2_lecs;
        for (int r = 0; r < inst.R; ++r) {
            if (st.room_p_lec[p1 * inst.R + r] >= 0) p1_lecs.push_back(st.room_p_lec[p1 * inst.R + r]);
            if (st.room_p_lec[p2 * inst.R + r] >= 0) p2_lecs.push_back(st.room_p_lec[p2 * inst.R + r]);
        }
        std::vector<uint8_t> in1(inst.L, 0), in2(inst.L, 0);
        std::vector<int> side1, side2;
        std::queue<std::pair<int, int>> q;
        in1[l] = 1;
        side1.push_back(l);
        q.push({l, 1});
        while (!q.empty()) {
            auto [u, s] = q.front();
            q.pop();
            int cu = inst.lectures[u].course_idx;
            if (s == 1) {
                if (inst.is_unavail(cu, p2)) return false;
                for (int v : p2_lecs) {
                    if (!in2[v] && inst.courses_conflict(cu, inst.lectures[v].course_idx)) {
                        in2[v] = 1;
                        side2.push_back(v);
                        q.push({v, 2});
                    }
                }
            } else {
                if (inst.is_unavail(cu, p1)) return false;
                for (int v : p1_lecs) {
                    if (!in1[v] && inst.courses_conflict(cu, inst.lectures[v].course_idx)) {
                        in1[v] = 1;
                        side1.push_back(v);
                        q.push({v, 1});
                    }
                }
            }
        }
        int new_c1 = static_cast<int>(p1_lecs.size()) - static_cast<int>(side1.size()) + static_cast<int>(side2.size());
        int new_c2 = static_cast<int>(p2_lecs.size()) - static_cast<int>(side2.size()) + static_cast<int>(side1.size());
        if (new_c1 > inst.R || new_c2 > inst.R) return false;

        int before = st.total_soft_cost;
        std::vector<std::pair<int, int>> saved1, saved2;
        for (int u : p1_lecs) {
            saved1.emplace_back(u, st.lec_r[u]);
            st.unassign(u);
        }
        for (int v : p2_lecs) {
            saved2.emplace_back(v, st.lec_r[v]);
            st.unassign(v);
        }
        std::vector<int> np1, np2;
        for (int u : p1_lecs) (in1[u] ? np2 : np1).push_back(u);
        for (int v : p2_lecs) (in2[v] ? np1 : np2).push_back(v);

        auto place_h = [&](int p, const std::vector<int>& lecs) {
            int m = static_cast<int>(lecs.size());
            if (m == 0) return;
            std::vector<int> cost(m * inst.R, 0);
            for (int i = 0; i < m; ++i) {
                int c = inst.lectures[lecs[i]].course_idx;
                for (int r = 0; r < inst.R; ++r) {
                    int ov = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                    int stab = (st.course_distinct_rooms[c] > 0 && st.course_room_cnt[c * inst.R + r] == 0) ? 1 : 0;
                    cost[i * inst.R + r] = ov + stab;
                }
            }
            auto chosen = hungarian_min_cost(m, inst.R, cost);
            for (int i = 0; i < m; ++i) st.assign(lecs[i], p, chosen[i]);
        };
        place_h(p1, np1);
        place_h(p2, np2);
        out_delta = st.total_soft_cost - before;

        if (!apply_best) {
            // Revert
            for (int u : np1) st.unassign(u);
            for (int v : np2) st.unassign(v);
            for (auto [u, r] : saved1) st.assign(u, p1, r);
            for (auto [v, r] : saved2) st.assign(v, p2, r);
        }
        return true;
    };

    const int sample_candidates = std::min(96, std::max(32, inst.L / 2));

    while (elapsed() < args.time_limit) {
        ++iter;
        // Candidate evaluation per iteration: sample across LectureMove, RoomMove, LectureSwap, KempeChain
        enum MoveType { MOVE_LEC, MOVE_SWAP, MOVE_KEMPE };
        MoveType best_type = MOVE_LEC;
        int best_l1 = -1, best_l2 = -1, best_np = -1, best_nr = -1;
        int best_delta = std::numeric_limits<int>::max();

        // 1. Sample LectureMove + RoomMove candidates
        for (int k = 0; k < sample_candidates; ++k) {
            int l = lec_dist(rng);
            int c = inst.lectures[l].course_idx;
            int old_p = st.lec_p[l];
            int old_r = st.lec_r[l];

            // Try either room-only move (25%) or period+room move (75%)
            if ((k & 3) == 0) {
                for (int r = 0; r < inst.R; ++r) {
                    if (r == old_r || st.room_p_lec[old_p * inst.R + r] != -1) continue;
                    int d = st.delta_move(l, old_p, r);
                    if (d < best_delta) {
                        best_delta = d;
                        best_type = MOVE_LEC;
                        best_l1 = l;
                        best_np = old_p;
                        best_nr = r;
                    }
                }
            } else {
                int np = per_dist(rng);
                if (np == old_p || !st.can_place_period(l, np)) continue;
                bool is_tabu = (tabu_until[c * inst.P + np] > iter);
                // Pick best available room in np
                int loc_best_r = -1;
                int loc_best_score = std::numeric_limits<int>::max();
                for (int r = 0; r < inst.R; ++r) {
                    if (st.room_p_lec[np * inst.R + r] != -1) continue;
                    int ov = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                    int stab = (st.course_distinct_rooms[c] > 0 && st.course_room_cnt[c * inst.R + r] == 0) ? 1 : 0;
                    if (ov + stab < loc_best_score) {
                        loc_best_score = ov + stab;
                        loc_best_r = r;
                    }
                }
                if (loc_best_r < 0) continue;
                int d = st.delta_move(l, np, loc_best_r);
                if (is_tabu && st.total_soft_cost + d >= best_cost) continue; // Aspiration
                if (d < best_delta) {
                    best_delta = d;
                    best_type = MOVE_LEC;
                    best_l1 = l;
                    best_np = np;
                    best_nr = loc_best_r;
                }
            }
        }

        // 2. Sample LectureSwap candidates
        const int swap_samples = std::max(24, sample_candidates / 2);
        for (int k = 0; k < swap_samples; ++k) {
            int l1 = lec_dist(rng);
            int l2 = lec_dist(rng);
            if (l1 == l2 || st.lec_p[l1] == st.lec_p[l2]) continue;
            int c1 = inst.lectures[l1].course_idx;
            int c2 = inst.lectures[l2].course_idx;
            if (c1 == c2) continue;
            int p1 = st.lec_p[l1], r1 = st.lec_r[l1];
            int p2 = st.lec_p[l2], r2 = st.lec_r[l2];
            if (inst.is_unavail(c1, p2) || inst.is_unavail(c2, p1)) continue;

            st.unassign(l1);
            st.unassign(l2);
            bool ok = st.can_place(l1, p2, r2) && st.can_place(l2, p1, r1);
            int d = 0;
            if (ok) {
                int before = st.total_soft_cost;
                st.assign(l1, p2, r2);
                st.assign(l2, p1, r1);
                // Re-estimate with quick revert
                st.unassign(l1);
                st.unassign(l2);
                // Compute swap delta safely using reset-free temporary
                int prev_cost = before;
                st.assign(l1, p1, r1);
                st.assign(l2, p2, r2);
                prev_cost = st.total_soft_cost;
                d = st.delta_swap(l1, l2);
                (void)prev_cost;
            } else {
                st.assign(l1, p1, r1);
                st.assign(l2, p2, r2);
                continue;
            }
            bool is_tabu = (tabu_until[c1 * inst.P + p2] > iter) && (tabu_until[c2 * inst.P + p1] > iter);
            if (is_tabu && st.total_soft_cost + d >= best_cost) continue;
            if (d < best_delta) {
                best_delta = d;
                best_type = MOVE_SWAP;
                best_l1 = l1;
                best_l2 = l2;
            }
        }

        // 3. Sample KempeChainMove candidates (every iteration, 6 candidates)
        for (int k = 0; k < 6; ++k) {
            int l = lec_dist(rng);
            int np = per_dist(rng);
            int c = inst.lectures[l].course_idx;
            if (np == st.lec_p[l]) continue;
            bool is_tabu = (tabu_until[c * inst.P + np] > iter);
            int kd = 0;
            if (try_kempe(l, np, false, kd)) {
                if (is_tabu && st.total_soft_cost + kd >= best_cost) continue;
                if (kd < best_delta) {
                    best_delta = kd;
                    best_type = MOVE_KEMPE;
                    best_l1 = l;
                    best_np = np;
                }
            }
        }

        // Apply best selected move
        if (best_l1 >= 0) {
            int tenure = base_tenure + tenure_dist(rng);
            if (best_type == MOVE_LEC) {
                int c = inst.lectures[best_l1].course_idx;
                int old_p = st.lec_p[best_l1];
                tabu_until[c * inst.P + old_p] = iter + tenure;
                st.apply_move(best_l1, best_np, best_nr);
            } else if (best_type == MOVE_SWAP) {
                int c1 = inst.lectures[best_l1].course_idx;
                int c2 = inst.lectures[best_l2].course_idx;
                tabu_until[c1 * inst.P + st.lec_p[best_l1]] = iter + tenure;
                tabu_until[c2 * inst.P + st.lec_p[best_l2]] = iter + tenure;
                st.apply_swap(best_l1, best_l2);
            } else {
                int c = inst.lectures[best_l1].course_idx;
                tabu_until[c * inst.P + st.lec_p[best_l1]] = iter + tenure;
                int kd = 0;
                try_kempe(best_l1, best_np, true, kd);
            }

            if (st.total_soft_cost < best_cost) {
                best_cost = st.total_soft_cost;
                best_bd = st.full_recompute_cost();
                best_p = st.lec_p;
                best_r = st.lec_r;
                last_improve_iter = iter;
                history.emplace_back(elapsed(), best_cost);
            }
        }

        // Diversification kick if stagnated
        if (iter - last_improve_iter > stagnation_limit) {
            for (int kick = 0; kick < 4; ++kick) {
                int l = lec_dist(rng);
                int np = per_dist(rng);
                int kd = 0;
                try_kempe(l, np, true, kd);
            }
            last_improve_iter = iter;
            if (st.total_soft_cost < best_cost) {
                best_cost = st.total_soft_cost;
                best_bd = st.full_recompute_cost();
                best_p = st.lec_p;
                best_r = st.lec_r;
                history.emplace_back(elapsed(), best_cost);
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
        "tabu",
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
