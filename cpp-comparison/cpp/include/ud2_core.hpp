#pragma once

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace ud2 {

struct Course {
    int idx;
    std::string course_id;
    int teacher_idx;
    int num_lectures;
    int min_working_days;
    int num_students;
};

struct Room {
    int idx;
    std::string room_id;
    int capacity;
};

struct Lecture {
    int idx;
    int course_idx;
    int order_in_course;
};

struct Instance {
    std::string name;
    int C = 0, R = 0, D = 0, ppd = 0, Q = 0, num_unavail = 0;
    int P = 0;
    int L = 0;
    int T = 0;

    std::vector<Course> courses;
    std::vector<Room> rooms;
    std::vector<std::vector<int>> curricula;        // q -> courses
    std::vector<std::vector<int>> course_curricula; // c -> curricula
    std::vector<std::vector<int>> course_conflicts; // c -> neighbor courses
    std::vector<uint8_t> conflict_mat;              // C * C symmetric
    std::vector<uint8_t> unavail_mat;               // C * P
    std::vector<uint64_t> course_avail_mask;        // C masks (valid when P <= 64)
    std::vector<Lecture> lectures;
    std::vector<std::vector<int>> course_lectures;  // c -> lecture indices

    bool is_unavail(int c, int p) const {
        return unavail_mat[c * P + p] != 0;
    }

    bool courses_conflict(int c1, int c2) const {
        return conflict_mat[c1 * C + c2] != 0;
    }

    static Instance load(const std::string& path) {
        std::ifstream in(path);
        if (!in) {
            throw std::runtime_error("Cannot open instance file: " + path);
        }
        Instance inst;
        if (!(in >> inst.name)) {
            throw std::runtime_error("Failed reading instance name");
        }
        if (!(in >> inst.C >> inst.R >> inst.D >> inst.ppd >> inst.Q >> inst.num_unavail)) {
            throw std::runtime_error("Failed reading instance header");
        }
        inst.P = inst.D * inst.ppd;
        if (inst.P > 64) {
            throw std::runtime_error("total_periods > 64 is not supported by uint64 bitmask");
        }

        inst.courses.resize(inst.C);
        inst.course_lectures.resize(inst.C);
        int max_t = -1;
        for (int c = 0; c < inst.C; ++c) {
            auto& crs = inst.courses[c];
            crs.idx = c;
            in >> crs.course_id >> crs.teacher_idx >> crs.num_lectures >> crs.min_working_days >> crs.num_students;
            max_t = std::max(max_t, crs.teacher_idx);
            for (int k = 0; k < crs.num_lectures; ++k) {
                int lec_idx = static_cast<int>(inst.lectures.size());
                inst.lectures.push_back({lec_idx, c, k});
                inst.course_lectures[c].push_back(lec_idx);
            }
        }
        inst.L = static_cast<int>(inst.lectures.size());
        inst.T = max_t + 1;

        inst.rooms.resize(inst.R);
        for (int r = 0; r < inst.R; ++r) {
            inst.rooms[r].idx = r;
            in >> inst.rooms[r].room_id >> inst.rooms[r].capacity;
        }

        inst.curricula.resize(inst.Q);
        inst.course_curricula.resize(inst.C);
        for (int q = 0; q < inst.Q; ++q) {
            int k;
            in >> k;
            inst.curricula[q].resize(k);
            for (int j = 0; j < k; ++j) {
                int c_idx;
                in >> c_idx;
                inst.curricula[q][j] = c_idx;
                inst.course_curricula[c_idx].push_back(q);
            }
        }

        inst.unavail_mat.assign(inst.C * inst.P, 0);
        uint64_t full_mask = (inst.P == 64) ? ~uint64_t(0) : ((uint64_t(1) << inst.P) - 1ULL);
        inst.course_avail_mask.assign(inst.C, full_mask);
        for (int i = 0; i < inst.num_unavail; ++i) {
            int c_idx, p_idx;
            in >> c_idx >> p_idx;
            inst.unavail_mat[c_idx * inst.P + p_idx] = 1;
            inst.course_avail_mask[c_idx] &= ~(uint64_t(1) << p_idx);
        }

        inst.course_conflicts.resize(inst.C);
        inst.conflict_mat.assign(inst.C * inst.C, 0);
        for (int c = 0; c < inst.C; ++c) {
            int deg;
            in >> deg;
            inst.course_conflicts[c].resize(deg);
            for (int j = 0; j < deg; ++j) {
                int u;
                in >> u;
                inst.course_conflicts[c][j] = u;
                inst.conflict_mat[c * inst.C + u] = 1;
            }
            inst.conflict_mat[c * inst.C + c] = 1;
        }
        return inst;
    }
};

// Solve rectangular min-cost assignment: m rows (lectures), n cols (rooms), m <= n.
// cost[i * n + j] is integer cost of assigning row i to col j.
inline std::vector<int> hungarian_min_cost(int m, int n, const std::vector<int>& cost) {
    if (m == 0) return {};
    const int INF = std::numeric_limits<int>::max() / 4;
    std::vector<int> u(m + 1, 0), v(n + 1, 0), p(n + 1, 0), way(n + 1, 0);
    for (int i = 1; i <= m; ++i) {
        p[0] = i;
        int j0 = 0;
        std::vector<int> minv(n + 1, INF);
        std::vector<uint8_t> used(n + 1, 0);
        do {
            used[j0] = 1;
            int i0 = p[j0], delta = INF, j1 = 0;
            for (int j = 1; j <= n; ++j) {
                if (!used[j]) {
                    int cur = cost[(i0 - 1) * n + (j - 1)] - u[i0] - v[j];
                    if (cur < minv[j]) {
                        minv[j] = cur;
                        way[j] = j0;
                    }
                    if (minv[j] < delta) {
                        delta = minv[j];
                        j1 = j;
                    }
                }
            }
            for (int j = 0; j <= n; ++j) {
                if (used[j]) {
                    u[p[j]] += delta;
                    v[j] -= delta;
                } else {
                    minv[j] -= delta;
                }
            }
            j0 = j1;
        } while (p[j0] != 0);
        do {
            int j1 = way[j0];
            p[j0] = p[j1];
            j0 = j1;
        } while (j0 != 0);
    }
    std::vector<int> ans(m, -1);
    for (int j = 1; j <= n; ++j) {
        if (p[j] > 0) ans[p[j] - 1] = j - 1;
    }
    return ans;
}

struct SoftBreakdown {
    int room_capacity = 0;
    int min_working_days = 0;
    int curriculum_compactness = 0;
    int room_stability = 0;
    int total() const {
        return room_capacity + min_working_days + curriculum_compactness + room_stability;
    }
};

struct UD2DeltaState {
    const Instance& inst;
    std::vector<int> lec_p;
    std::vector<int> lec_r;

    std::vector<int> course_day_cnt;        // C * D
    std::vector<int> course_days_present;   // C
    std::vector<int> course_room_cnt;       // C * R
    std::vector<int> course_distinct_rooms; // C
    std::vector<int> curr_dp_cnt;           // Q * P
    std::vector<int> room_p_lec;            // P * R (-1 if empty)
    std::vector<int> course_p_cnt;          // C * P
    std::vector<int> teacher_p_cnt;         // T * P
    std::vector<int> period_cnt;            // P

    int room_cap_cost = 0;
    int min_days_cost = 0;
    int curr_comp_cost = 0;
    int room_stab_cost = 0;
    int total_soft_cost = 0;

    explicit UD2DeltaState(const Instance& instance)
        : inst(instance),
          lec_p(instance.L, -1),
          lec_r(instance.L, -1),
          course_day_cnt(instance.C * instance.D, 0),
          course_days_present(instance.C, 0),
          course_room_cnt(instance.C * instance.R, 0),
          course_distinct_rooms(instance.C, 0),
          curr_dp_cnt(instance.Q * instance.P, 0),
          room_p_lec(instance.P * instance.R, -1),
          course_p_cnt(instance.C * instance.P, 0),
          teacher_p_cnt(instance.T * instance.P, 0),
          period_cnt(instance.P, 0) {
        recompute_min_days_base();
    }

    void recompute_min_days_base() {
        min_days_cost = 0;
        for (int c = 0; c < inst.C; ++c) {
            int short_d = std::max(0, inst.courses[c].min_working_days - course_days_present[c]);
            min_days_cost += 5 * short_d;
        }
        total_soft_cost = room_cap_cost + min_days_cost + curr_comp_cost + room_stab_cost;
    }

    int row_isolated_cost(int q, int d) const {
        const int ppd = inst.ppd;
        const int base = q * inst.P + d * ppd;
        int pen = 0;
        for (int s = 0; s < ppd; ++s) {
            int occ = curr_dp_cnt[base + s];
            if (occ > 0) {
                bool left = (s > 0 && curr_dp_cnt[base + s - 1] > 0);
                bool right = (s + 1 < ppd && curr_dp_cnt[base + s + 1] > 0);
                if (!left && !right) pen += 2 * occ;
            }
        }
        return pen;
    }

    int row_isolated_cost_hyp(int q, int d, int s1, int dlt1, int s2 = -1, int dlt2 = 0) const {
        const int ppd = inst.ppd;
        const int base = q * inst.P + d * ppd;
        auto get_occ = [&](int s) -> int {
            int val = curr_dp_cnt[base + s];
            if (s == s1) val += dlt1;
            if (s == s2) val += dlt2;
            return val;
        };
        int pen = 0;
        for (int s = 0; s < ppd; ++s) {
            int occ = get_occ(s);
            if (occ > 0) {
                bool left = (s > 0 && get_occ(s - 1) > 0);
                bool right = (s + 1 < ppd && get_occ(s + 1) > 0);
                if (!left && !right) pen += 2 * occ;
            }
        }
        return pen;
    }

    void reset_from(const std::vector<int>& periods, const std::vector<int>& rooms) {
        std::fill(lec_p.begin(), lec_p.end(), -1);
        std::fill(lec_r.begin(), lec_r.end(), -1);
        std::fill(course_day_cnt.begin(), course_day_cnt.end(), 0);
        std::fill(course_days_present.begin(), course_days_present.end(), 0);
        std::fill(course_room_cnt.begin(), course_room_cnt.end(), 0);
        std::fill(course_distinct_rooms.begin(), course_distinct_rooms.end(), 0);
        std::fill(curr_dp_cnt.begin(), curr_dp_cnt.end(), 0);
        std::fill(room_p_lec.begin(), room_p_lec.end(), -1);
        std::fill(course_p_cnt.begin(), course_p_cnt.end(), 0);
        std::fill(teacher_p_cnt.begin(), teacher_p_cnt.end(), 0);
        std::fill(period_cnt.begin(), period_cnt.end(), 0);
        room_cap_cost = 0;
        curr_comp_cost = 0;
        room_stab_cost = 0;
        recompute_min_days_base();
        for (int l = 0; l < inst.L; ++l) {
            if (periods[l] >= 0 && rooms[l] >= 0) {
                assign(l, periods[l], rooms[l]);
            }
        }
    }

    bool can_place_period(int l, int p) const {
        int c = inst.lectures[l].course_idx;
        if (inst.is_unavail(c, p)) return false;
        if (course_p_cnt[c * inst.P + p] > 0) return false;
        int t = inst.courses[c].teacher_idx;
        if (teacher_p_cnt[t * inst.P + p] > 0) return false;
        for (int q : inst.course_curricula[c]) {
            if (curr_dp_cnt[q * inst.P + p] > 0) return false;
        }
        return true;
    }

    bool can_place(int l, int p, int r) const {
        if (room_p_lec[p * inst.R + r] != -1) return false;
        return can_place_period(l, p);
    }

    void assign(int l, int p, int r) {
        int c = inst.lectures[l].course_idx;
        int d = p / inst.ppd;
        int t = inst.courses[c].teacher_idx;

        lec_p[l] = p;
        lec_r[l] = r;
        room_p_lec[p * inst.R + r] = l;
        course_p_cnt[c * inst.P + p] += 1;
        teacher_p_cnt[t * inst.P + p] += 1;
        period_cnt[p] += 1;

        // Room capacity
        int ov = inst.courses[c].num_students - inst.rooms[r].capacity;
        if (ov > 0) room_cap_cost += ov;

        // Min working days
        int& cdc = course_day_cnt[c * inst.D + d];
        if (cdc == 0) {
            int old_days = course_days_present[c];
            course_days_present[c] = old_days + 1;
            if (old_days < inst.courses[c].min_working_days) {
                min_days_cost -= 5;
            }
        }
        cdc += 1;

        // Room stability
        int& crc = course_room_cnt[c * inst.R + r];
        if (crc == 0) {
            int old_rooms = course_distinct_rooms[c];
            course_distinct_rooms[c] = old_rooms + 1;
            if (old_rooms >= 1) room_stab_cost += 1;
        }
        crc += 1;

        // Curriculum compactness
        for (int q : inst.course_curricula[c]) {
            int before_row = row_isolated_cost(q, d);
            curr_dp_cnt[q * inst.P + p] += 1;
            int after_row = row_isolated_cost(q, d);
            curr_comp_cost += (after_row - before_row);
        }
        total_soft_cost = room_cap_cost + min_days_cost + curr_comp_cost + room_stab_cost;
    }

    void unassign(int l) {
        int p = lec_p[l];
        int r = lec_r[l];
        if (p < 0 || r < 0) return;

        int c = inst.lectures[l].course_idx;
        int d = p / inst.ppd;
        int t = inst.courses[c].teacher_idx;

        lec_p[l] = -1;
        lec_r[l] = -1;
        room_p_lec[p * inst.R + r] = -1;
        course_p_cnt[c * inst.P + p] -= 1;
        teacher_p_cnt[t * inst.P + p] -= 1;
        period_cnt[p] -= 1;

        int ov = inst.courses[c].num_students - inst.rooms[r].capacity;
        if (ov > 0) room_cap_cost -= ov;

        int& cdc = course_day_cnt[c * inst.D + d];
        cdc -= 1;
        if (cdc == 0) {
            int new_days = course_days_present[c] - 1;
            course_days_present[c] = new_days;
            if (new_days < inst.courses[c].min_working_days) {
                min_days_cost += 5;
            }
        }

        int& crc = course_room_cnt[c * inst.R + r];
        crc -= 1;
        if (crc == 0) {
            int new_rooms = course_distinct_rooms[c] - 1;
            course_distinct_rooms[c] = new_rooms;
            if (new_rooms >= 1) room_stab_cost -= 1;
        }

        for (int q : inst.course_curricula[c]) {
            int before_row = row_isolated_cost(q, d);
            curr_dp_cnt[q * inst.P + p] -= 1;
            int after_row = row_isolated_cost(q, d);
            curr_comp_cost += (after_row - before_row);
        }
        total_soft_cost = room_cap_cost + min_days_cost + curr_comp_cost + room_stab_cost;
    }

    int delta_assign(int l, int p, int r) const {
        int c = inst.lectures[l].course_idx;
        int d = p / inst.ppd;
        int s = p % inst.ppd;
        int delta = 0;

        int ov = inst.courses[c].num_students - inst.rooms[r].capacity;
        if (ov > 0) delta += ov;

        if (course_day_cnt[c * inst.D + d] == 0 && course_days_present[c] < inst.courses[c].min_working_days) {
            delta -= 5;
        }
        if (course_room_cnt[c * inst.R + r] == 0 && course_distinct_rooms[c] >= 1) {
            delta += 1;
        }
        for (int q : inst.course_curricula[c]) {
            int before_row = row_isolated_cost(q, d);
            int after_row = row_isolated_cost_hyp(q, d, s, +1);
            delta += (after_row - before_row);
        }
        return delta;
    }

    int delta_move(int l, int new_p, int new_r) const {
        int old_p = lec_p[l];
        int old_r = lec_r[l];
        if (old_p == new_p && old_r == new_r) return 0;

        int c = inst.lectures[l].course_idx;
        int old_d = old_p / inst.ppd;
        int old_s = old_p % inst.ppd;
        int new_d = new_p / inst.ppd;
        int new_s = new_p % inst.ppd;
        int delta = 0;

        // Room capacity
        if (old_r != new_r) {
            int old_ov = std::max(0, inst.courses[c].num_students - inst.rooms[old_r].capacity);
            int new_ov = std::max(0, inst.courses[c].num_students - inst.rooms[new_r].capacity);
            delta += (new_ov - old_ov);

            // Room stability
            bool lose_old = (course_room_cnt[c * inst.R + old_r] == 1);
            bool gain_new = (course_room_cnt[c * inst.R + new_r] == 0);
            int new_distinct = course_distinct_rooms[c] - (lose_old ? 1 : 0) + (gain_new ? 1 : 0);
            int old_pen = std::max(0, course_distinct_rooms[c] - 1);
            int new_pen = std::max(0, new_distinct - 1);
            delta += (new_pen - old_pen);
        }

        // Min working days
        if (old_d != new_d) {
            bool lose_d = (course_day_cnt[c * inst.D + old_d] == 1);
            bool gain_d = (course_day_cnt[c * inst.D + new_d] == 0);
            int new_days = course_days_present[c] - (lose_d ? 1 : 0) + (gain_d ? 1 : 0);
            int old_short = std::max(0, inst.courses[c].min_working_days - course_days_present[c]);
            int new_short = std::max(0, inst.courses[c].min_working_days - new_days);
            delta += 5 * (new_short - old_short);
        }

        // Curriculum compactness
        if (old_p != new_p) {
            for (int q : inst.course_curricula[c]) {
                if (old_d == new_d) {
                    int b = row_isolated_cost(q, old_d);
                    int a = row_isolated_cost_hyp(q, old_d, old_s, -1, new_s, +1);
                    delta += (a - b);
                } else {
                    int b1 = row_isolated_cost(q, old_d);
                    int a1 = row_isolated_cost_hyp(q, old_d, old_s, -1);
                    int b2 = row_isolated_cost(q, new_d);
                    int a2 = row_isolated_cost_hyp(q, new_d, new_s, +1);
                    delta += (a1 - b1) + (a2 - b2);
                }
            }
        }
        return delta;
    }

    void apply_move(int l, int new_p, int new_r) {
        unassign(l);
        assign(l, new_p, new_r);
    }

    int delta_swap(int l1, int l2) {
        int p1 = lec_p[l1], r1 = lec_r[l1];
        int p2 = lec_p[l2], r2 = lec_r[l2];
        int before = total_soft_cost;
        unassign(l1);
        unassign(l2);
        assign(l1, p2, r2);
        assign(l2, p1, r1);
        int delta = total_soft_cost - before;
        unassign(l1);
        unassign(l2);
        assign(l1, p1, r1);
        assign(l2, p2, r2);
        return delta;
    }

    void apply_swap(int l1, int l2) {
        int p1 = lec_p[l1], r1 = lec_r[l1];
        int p2 = lec_p[l2], r2 = lec_r[l2];
        unassign(l1);
        unassign(l2);
        assign(l1, p2, r2);
        assign(l2, p1, r1);
    }

    SoftBreakdown full_recompute_cost() const {
        SoftBreakdown bd;
        std::vector<int> c_days(inst.C * inst.D, 0);
        std::vector<int> c_rooms(inst.C * inst.R, 0);
        std::vector<int> q_dp(inst.Q * inst.P, 0);
        for (int l = 0; l < inst.L; ++l) {
            int p = lec_p[l], r = lec_r[l];
            if (p < 0 || r < 0) continue;
            int c = inst.lectures[l].course_idx;
            int d = p / inst.ppd;
            c_days[c * inst.D + d] = 1;
            c_rooms[c * inst.R + r] = 1;
            int ov = inst.courses[c].num_students - inst.rooms[r].capacity;
            if (ov > 0) bd.room_capacity += ov;
            for (int q : inst.course_curricula[c]) {
                q_dp[q * inst.P + p] += 1;
            }
        }
        for (int c = 0; c < inst.C; ++c) {
            int d_cnt = 0;
            for (int d = 0; d < inst.D; ++d) d_cnt += c_days[c * inst.D + d];
            if (d_cnt < inst.courses[c].min_working_days) {
                bd.min_working_days += 5 * (inst.courses[c].min_working_days - d_cnt);
            }
            int r_cnt = 0;
            for (int r = 0; r < inst.R; ++r) r_cnt += c_rooms[c * inst.R + r];
            if (r_cnt > 1) bd.room_stability += (r_cnt - 1);
        }
        for (int q = 0; q < inst.Q; ++q) {
            for (int d = 0; d < inst.D; ++d) {
                int base = q * inst.P + d * inst.ppd;
                for (int s = 0; s < inst.ppd; ++s) {
                    int occ = q_dp[base + s];
                    if (occ > 0) {
                        bool left = (s > 0 && q_dp[base + s - 1] > 0);
                        bool right = (s + 1 < inst.ppd && q_dp[base + s + 1] > 0);
                        if (!left && !right) bd.curriculum_compactness += 2 * occ;
                    }
                }
            }
        }
        return bd;
    }

    int count_hard_violations() const {
        int v = 0;
        std::vector<int> cp(inst.C * inst.P, 0);
        std::vector<int> rp(inst.R * inst.P, 0);
        std::vector<int> tp(inst.T * inst.P, 0);
        std::vector<int> qp(inst.Q * inst.P, 0);
        for (int l = 0; l < inst.L; ++l) {
            int p = lec_p[l], r = lec_r[l];
            if (p < 0 || p >= inst.P || r < 0 || r >= inst.R) {
                ++v;
                continue;
            }
            int c = inst.lectures[l].course_idx;
            if (inst.is_unavail(c, p)) ++v;
            if (++cp[c * inst.P + p] > 1) ++v;
            if (++rp[r * inst.P + p] > 1) ++v;
            int t = inst.courses[c].teacher_idx;
            if (++tp[t * inst.P + p] > 1) ++v;
            for (int q : inst.course_curricula[c]) {
                if (++qp[q * inst.P + p] > 1) ++v;
            }
        }
        return v;
    }

    // Re-optimize rooms for a single period p using Hungarian min-cost matching
    void optimize_rooms_for_period(int p) {
        std::vector<int> lecs;
        for (int r = 0; r < inst.R; ++r) {
            int l = room_p_lec[p * inst.R + r];
            if (l >= 0) lecs.push_back(l);
        }
        int m = static_cast<int>(lecs.size());
        if (m == 0) return;

        for (int l : lecs) unassign(l);
        std::vector<int> cost(m * inst.R, 0);
        for (int i = 0; i < m; ++i) {
            int c = inst.lectures[lecs[i]].course_idx;
            for (int r = 0; r < inst.R; ++r) {
                int ov = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                int stab = (course_distinct_rooms[c] > 0 && course_room_cnt[c * inst.R + r] == 0) ? 1 : 0;
                cost[i * inst.R + r] = ov + stab;
            }
        }
        auto chosen = hungarian_min_cost(m, inst.R, cost);
        for (int i = 0; i < m; ++i) {
            assign(lecs[i], p, chosen[i]);
        }
    }
};

inline std::vector<int> assign_all_rooms_hungarian(const Instance& inst, const std::vector<int>& lec_periods) {
    std::vector<std::vector<int>> by_p(inst.P);
    for (int l = 0; l < inst.L; ++l) {
        if (lec_periods[l] >= 0) by_p[lec_periods[l]].push_back(l);
    }
    std::vector<int> p_order(inst.P);
    std::iota(p_order.begin(), p_order.end(), 0);
    std::sort(p_order.begin(), p_order.end(), [&](int a, int b) {
        return by_p[a].size() > by_p[b].size();
    });

    std::vector<int> lec_rooms(inst.L, -1);
    std::vector<int> c_room_cnt(inst.C * inst.R, 0);
    std::vector<int> c_distinct(inst.C, 0);

    for (int p : p_order) {
        const auto& lecs = by_p[p];
        int m = static_cast<int>(lecs.size());
        if (m == 0) continue;
        std::vector<int> cost(m * inst.R, 0);
        for (int i = 0; i < m; ++i) {
            int c = inst.lectures[lecs[i]].course_idx;
            for (int r = 0; r < inst.R; ++r) {
                int ov = std::max(0, inst.courses[c].num_students - inst.rooms[r].capacity);
                int stab = (c_distinct[c] > 0 && c_room_cnt[c * inst.R + r] == 0) ? 1 : 0;
                cost[i * inst.R + r] = ov + stab;
            }
        }
        auto chosen = hungarian_min_cost(m, inst.R, cost);
        for (int i = 0; i < m; ++i) {
            int l = lecs[i];
            int r = chosen[i];
            int c = inst.lectures[l].course_idx;
            lec_rooms[l] = r;
            if (c_room_cnt[c * inst.R + r]++ == 0) c_distinct[c] += 1;
        }
    }
    return lec_rooms;
}

// Fast initial feasible period constructor (MRV + FC with randomized restarts)
inline bool construct_initial_periods(
    const Instance& inst,
    std::vector<int>& out_periods,
    std::mt19937_64& rng,
    double time_limit_sec) {
    auto t0 = std::chrono::steady_clock::now();
    auto elapsed = [&]() {
        return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    };

    const int L = inst.L;
    const int P = inst.P;
    std::vector<std::vector<int>> lec_adj(L);
    for (int i = 0; i < L; ++i) {
        int ci = inst.lectures[i].course_idx;
        for (int j = i + 1; j < L; ++j) {
            int cj = inst.lectures[j].course_idx;
            if (inst.courses_conflict(ci, cj)) {
                lec_adj[i].push_back(j);
                lec_adj[j].push_back(i);
            }
        }
    }

    for (int attempt = 0; elapsed() < time_limit_sec; ++attempt) {
        std::vector<uint64_t> dom(L);
        for (int l = 0; l < L; ++l) {
            dom[l] = inst.course_avail_mask[inst.lectures[l].course_idx];
        }
        std::vector<int> assign(L, -1);
        std::vector<int> p_cnt(P, 0);
        std::vector<uint8_t> unassigned(L, 1);
        int remaining = L;
        long long bt_budget = 5000LL * (attempt + 1);
        long long bt = 0;
        bool timed_out = false;

        auto dfs = [&](auto& self) -> bool {
            if (remaining == 0) return true;
            if (bt > bt_budget || elapsed() >= time_limit_sec) {
                timed_out = true;
                return false;
            }
            // Select MRV + live degree
            int best_v = -1;
            int best_sz = 10000;
            int best_deg = -1;
            for (int v = 0; v < L; ++v) {
                if (!unassigned[v]) continue;
                int sz = __builtin_popcountll(dom[v]);
                if (sz == 0) return false;
                if (sz < best_sz) {
                    best_sz = sz;
                    best_v = v;
                    best_deg = -1;
                } else if (sz == best_sz) {
                    if (best_deg < 0) {
                        best_deg = 0;
                        for (int u : lec_adj[best_v]) best_deg += unassigned[u];
                    }
                    int d = 0;
                    for (int u : lec_adj[v]) d += unassigned[u];
                    if (d > best_deg) {
                        best_deg = d;
                        best_v = v;
                    }
                }
            }

            // Collect valid periods with lecture symmetry bounds
            int c = inst.lectures[best_v].course_idx;
            int ord = inst.lectures[best_v].order_in_course;
            int lo_p = 0, hi_p = P - 1;
            if (ord > 0) {
                int prev_l = inst.course_lectures[c][ord - 1];
                if (assign[prev_l] >= 0) lo_p = assign[prev_l] + 1;
            }
            if (ord + 1 < inst.courses[c].num_lectures) {
                int next_l = inst.course_lectures[c][ord + 1];
                if (assign[next_l] >= 0) hi_p = assign[next_l] - 1;
            }

            std::vector<int> vals;
            uint64_t mask = dom[best_v];
            for (int p = lo_p; p <= hi_p; ++p) {
                if ((mask >> p) & 1ULL) vals.push_back(p);
            }
            if (attempt > 0) {
                std::shuffle(vals.begin(), vals.end(), rng);
            } else {
                std::sort(vals.begin(), vals.end(), [&](int a, int b) {
                    return p_cnt[a] < p_cnt[b];
                });
            }

            unassigned[best_v] = 0;
            --remaining;
            for (int p : vals) {
                assign[best_v] = p;
                ++p_cnt[p];
                std::vector<std::pair<int, uint64_t>> saved;
                bool ok = true;
                uint64_t bit = ~(uint64_t(1) << p);

                for (int u : lec_adj[best_v]) {
                    if (!unassigned[u]) continue;
                    if ((dom[u] >> p) & 1ULL) {
                        saved.emplace_back(u, dom[u]);
                        dom[u] &= bit;
                        if (dom[u] == 0) {
                            ok = false;
                            break;
                        }
                    }
                }
                if (ok && p_cnt[p] == inst.R) {
                    for (int u = 0; u < L; ++u) {
                        if (!unassigned[u]) continue;
                        if ((dom[u] >> p) & 1ULL) {
                            saved.emplace_back(u, dom[u]);
                            dom[u] &= bit;
                            if (dom[u] == 0) {
                                ok = false;
                                break;
                            }
                        }
                    }
                }
                if (ok && self(self)) return true;

                for (auto it = saved.rbegin(); it != saved.rend(); ++it) {
                    dom[it->first] = it->second;
                }
                --p_cnt[p];
                assign[best_v] = -1;
                if (timed_out) break;
            }
            ++remaining;
            unassigned[best_v] = 1;
            ++bt;
            return false;
        };

        if (dfs(dfs)) {
            out_periods = std::move(assign);
            return true;
        }
    }
    return false;
}

struct CLIArgs {
    std::string input;
    double time_limit = 60.0;
    uint64_t seed = 0;
    int threads = 1;
    std::string out_sol;
    std::string out_meta;
    std::string heuristic = "dom_wdeg";
    bool stop_first = false;
    bool selftest = false;
};

inline CLIArgs parse_cli(int argc, char** argv) {
    CLIArgs args;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto need = [&](const std::string& flag) -> std::string {
            if (i + 1 >= argc) throw std::runtime_error("Missing value for " + flag);
            return argv[++i];
        };
        if (a == "--input") args.input = need(a);
        else if (a == "--time-limit") args.time_limit = std::stod(need(a));
        else if (a == "--seed") args.seed = std::stoull(need(a));
        else if (a == "--threads") args.threads = std::stoi(need(a));
        else if (a == "--out-sol") args.out_sol = need(a);
        else if (a == "--out-meta") args.out_meta = need(a);
        else if (a == "--heuristic") args.heuristic = need(a);
        else if (a == "--stop-first") args.stop_first = true;
        else if (a == "--selftest") {
            args.selftest = true;
            if (i + 1 < argc && argv[i + 1][0] != '-') {
                args.input = argv[++i];
            }
        }
    }
    return args;
}

inline void write_sol_file(
    const std::string& path,
    const Instance& inst,
    const std::vector<int>& lec_p,
    const std::vector<int>& lec_r) {
    if (path.empty()) return;
    std::filesystem::path fp(path);
    if (!fp.parent_path().empty()) std::filesystem::create_directories(fp.parent_path());
    std::ofstream out(path);
    if (!out) throw std::runtime_error("Cannot write .sol: " + path);
    for (int l = 0; l < inst.L; ++l) {
        int p = lec_p[l], r = lec_r[l];
        if (p < 0 || r < 0) continue;
        int day = p / inst.ppd;
        int slot = p % inst.ppd;
        const auto& c = inst.courses[inst.lectures[l].course_idx];
        out << c.course_id << " " << inst.rooms[r].room_id << " " << day << " " << slot << "\n";
    }
}

inline void write_meta_json(
    const std::string& path,
    const std::string& solver,
    const std::string& instance_name,
    uint64_t seed,
    int threads,
    const std::string& status,
    bool feasible,
    int hard_violations,
    int soft_cost,
    bool has_cost,
    const SoftBreakdown& bd,
    double elapsed_seconds,
    double model_build_seconds,
    double first_feasible_seconds,
    bool has_ttff,
    long long nodes_or_iters,
    long long backtracks,
    long long restarts,
    const std::vector<std::pair<double, int>>& history) {
    if (path.empty()) return;
    std::filesystem::path fp(path);
    if (!fp.parent_path().empty()) std::filesystem::create_directories(fp.parent_path());
    std::ofstream out(path);
    if (!out) throw std::runtime_error("Cannot write meta json: " + path);
    out << std::fixed << std::setprecision(6);
    out << "{\n";
    out << "  \"solver\": \"" << solver << "\",\n";
    out << "  \"instance\": \"" << instance_name << "\",\n";
    out << "  \"seed\": " << seed << ",\n";
    out << "  \"threads\": " << threads << ",\n";
    out << "  \"status\": \"" << status << "\",\n";
    out << "  \"feasible\": " << (feasible ? "true" : "false") << ",\n";
    out << "  \"hard_violations\": " << hard_violations << ",\n";
    if (has_cost) {
        out << "  \"soft_cost\": " << soft_cost << ",\n";
        out << "  \"soft_breakdown\": {\n";
        out << "    \"room_capacity\": " << bd.room_capacity << ",\n";
        out << "    \"min_working_days\": " << bd.min_working_days << ",\n";
        out << "    \"curriculum_compactness\": " << bd.curriculum_compactness << ",\n";
        out << "    \"room_stability\": " << bd.room_stability << "\n";
        out << "  },\n";
    } else {
        out << "  \"soft_cost\": null,\n";
        out << "  \"soft_breakdown\": null,\n";
    }
    out << "  \"best_bound\": null,\n";
    out << "  \"mip_gap\": null,\n";
    out << "  \"elapsed_seconds\": " << elapsed_seconds << ",\n";
    out << "  \"model_build_seconds\": " << model_build_seconds << ",\n";
    if (has_ttff) {
        out << "  \"first_feasible_seconds\": " << first_feasible_seconds << ",\n";
    } else {
        out << "  \"first_feasible_seconds\": null,\n";
    }
    out << "  \"nodes_or_iters\": " << nodes_or_iters << ",\n";
    out << "  \"backtracks\": " << backtracks << ",\n";
    out << "  \"restarts\": " << restarts << ",\n";
    out << "  \"history\": [";
    for (size_t i = 0; i < history.size(); ++i) {
        if (i > 0) out << ", ";
        out << "[" << history[i].first << ", " << history[i].second << "]";
    }
    out << "]\n";
    out << "}\n";
}

} // namespace ud2
