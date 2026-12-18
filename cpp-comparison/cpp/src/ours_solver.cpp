// C++20 port of the 19 configurations of algorithm-comparison (Python) for CB-CTT/UD2,
// plus Trung Anh's csp_direct_ls (Python) which shares the MRV+degree+FC core.
// Semantics follow the Python sources line by line (variable/value order, tie-breaks,
// option defaults); only data structures differ (bitsets, counters instead of lists).
//
//   ours_solver.exe --algo NAME --input X.in --time-limit T --seed S
//                   [--memory-mb 512] [--stop-first] --out-sol F --out-meta F
//
// Sources ported: algorithms/{bfs,dfs,ucs,astar,greedy}, common/{state_space,search_engine,
// heuristics}, algorithms/extended.py, timetable_ai/core.py (solve, improve_schedule),
// timetable_ai/repair.py (repair_schedule with previous = {}), cb_ctt/solvers/csp_direct_ls.py.
#include "ud2_core.hpp"

#define NOMINMAX
#include <windows.h>
#include <psapi.h>

#include <deque>
#include <functional>
#include <map>
#include <optional>
#include <queue>
#include <set>
#include <unordered_set>

using namespace ud2;
using Clock = std::chrono::steady_clock;

struct Timeout {};
struct MemLimit {};
struct StopFirst {};

static size_t private_bytes() {
    PROCESS_MEMORY_COUNTERS_EX pmc{};
    if (GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&pmc), sizeof(pmc)))
        return pmc.PrivateUsage;
    return 0;
}

// ---------------------------------------------------------------------------------------
// Shared context: lectures in course order (= Python session order), values v = p*R + r
// in (day, period, room-file-order) order, exactly like core.domain.
// ---------------------------------------------------------------------------------------
struct Ctx {
    const Instance& I;
    int L, P, R, C, V;
    std::vector<int> lc;                 // lecture -> course
    std::vector<std::vector<int>> dom;   // static unary domain per lecture
    std::vector<int> over;               // C*R room-capacity overflow
    std::vector<int> mwd;                // min working days, capped at #lectures (loader rule)
    Clock::time_point t0, deadline;
    size_t mem_limit;
    unsigned long long ticks = 0;
    bool stop_first = false;

    // incumbent (best feasible, lowest UD2 cost)
    std::vector<int> best;
    long long best_cost = -1;
    double first_time = -1;
    std::vector<std::pair<double, int>> history;

    Ctx(const Instance& inst, double tl, size_t mem) : I(inst) {
        L = I.L; P = I.P; R = I.R; C = I.C; V = P * R;
        t0 = Clock::now();
        deadline = t0 + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(tl));
        mem_limit = mem;
        lc.resize(L);
        for (int l = 0; l < L; ++l) lc[l] = I.lectures[l].course_idx;
        over.assign(C * R, 0);
        for (int c = 0; c < C; ++c)
            for (int r = 0; r < R; ++r) over[c * R + r] = std::max(0, I.courses[c].num_students - I.rooms[r].capacity);
        mwd.resize(C);
        for (int c = 0; c < C; ++c) mwd[c] = std::min(I.courses[c].min_working_days, I.courses[c].num_lectures);
        std::vector<std::vector<int>> cdom(C);
        for (int c = 0; c < C; ++c)
            for (int p = 0; p < P; ++p)
                if (!I.is_unavail(c, p))
                    for (int r = 0; r < R; ++r) cdom[c].push_back(p * R + r);
        dom.resize(L);
        for (int l = 0; l < L; ++l) dom[l] = cdom[lc[l]];
    }
    double elapsed() const { return std::chrono::duration<double>(Clock::now() - t0).count(); }
    inline void tick() {
        if ((++ticks & 1023ULL) == 0) {
            if (Clock::now() >= deadline) throw Timeout{};
            if ((ticks & 65535ULL) == 0 && mem_limit && private_bytes() > mem_limit) throw MemLimit{};
        }
    }
    void check_mem() { if (mem_limit && private_bytes() > mem_limit) throw MemLimit{}; }
    inline bool conf(int c1, int c2) const { return I.conflict_mat[c1 * C + c2] != 0; }  // same course/teacher/curriculum
    inline bool clash(int l1, int v1, int l2, int v2) const {
        return v1 / R == v2 / R && (v1 % R == v2 % R || conf(lc[l1], lc[l2]));
    }
    inline bool avail(int l, int p) const { return !I.is_unavail(lc[l], p); }

    // score_parts on a complete (possibly conflicting) assignment: set semantics.
    SoftBreakdown parts(const std::vector<int>& val) const {
        SoftBreakdown b;
        std::vector<uint8_t> dayset(C * I.D, 0), occ(I.Q * P, 0);
        std::vector<std::vector<int>> rooms(C);
        for (int l = 0; l < L; ++l) {
            int c = lc[l], p = val[l] / R, r = val[l] % R;
            b.room_capacity += over[c * R + r];
            dayset[c * I.D + p / I.ppd] = 1;
            if (std::find(rooms[c].begin(), rooms[c].end(), r) == rooms[c].end()) rooms[c].push_back(r);
            for (int q : I.course_curricula[c]) occ[q * P + p] = 1;
        }
        for (int c = 0; c < C; ++c) {
            if (!rooms[c].empty()) b.room_stability += (int)rooms[c].size() - 1;
            int days = 0;
            for (int d = 0; d < I.D; ++d) days += dayset[c * I.D + d];
            b.min_working_days += 5 * std::max(0, mwd[c] - days);
        }
        for (int q = 0; q < I.Q; ++q)
            for (int p = 0; p < P; ++p) {
                if (!occ[q * P + p]) continue;
                int s = p % I.ppd;
                bool left = s > 0 && occ[q * P + p - 1], right = s + 1 < I.ppd && occ[q * P + p + 1];
                if (!left && !right) b.curriculum_compactness += 2;
            }
        return b;
    }
    long long cost(const std::vector<int>& val) const { return parts(val).total(); }

    // candidate_pairs + conflict: number of conflicting pairs.
    long long violations(const std::vector<int>& val) const {
        thread_local std::vector<std::vector<int>> byp;
        byp.assign(P, {});
        long long n = 0;
        for (int l = 0; l < L; ++l) {
            int p = val[l] / R;
            for (int j : byp[p]) n += clash(l, val[l], j, val[j]);
            byp[p].push_back(l);
        }
        return n;
    }
    void record(const std::vector<int>& val, long long c) {
        if (best_cost < 0 || c < best_cost) {
            best = val; best_cost = c;
            if (first_time < 0) first_time = elapsed();
            history.push_back({elapsed(), (int)c});
            if (stop_first) throw StopFirst{};
        }
    }
    // key = (violations, cost); records feasible states like extended.evaluate.
    std::pair<long long, long long> evaluate(const std::vector<int>& val) {
        tick();
        long long v = violations(val), c = cost(val);
        if (v == 0) record(val, c);
        return {v, c};
    }
    long long upper_utility() const {  // objective_upper_bounds (ud2)
        int capmin = I.rooms[0].capacity;
        for (auto& r : I.rooms) capmin = std::min(capmin, r.capacity);
        long long u = L;
        for (int l = 0; l < L; ++l)
            u += std::max(0, I.courses[lc[l]].num_students - capmin) + 2 * (long long)I.course_curricula[lc[l]].size();
        for (int c = 0; c < C; ++c) u += 5LL * mwd[c];
        return u;
    }
};

// ---------------------------------------------------------------------------------------
// Occupancy of a partial/complete schedule: O(1) conflict test for a (lecture, value).
// ---------------------------------------------------------------------------------------
struct Occ {
    const Ctx& X;
    std::vector<int> room;   // V: number of lectures in (p, r)
    std::vector<int> block;  // C*P: assigned lectures at p conflicting with course c
    explicit Occ(const Ctx& x) : X(x), room(x.V, 0), block(x.C * x.P, 0) {}
    void add(int l, int v, int d) {
        room[v] += d;
        int c = X.lc[l], p = v / X.R;
        for (int c2 = 0; c2 < X.C; ++c2)
            if (X.conf(c, c2)) block[c2 * X.P + p] += d;
    }
    bool clashes(int l, int v) const { return room[v] > 0 || block[X.lc[l] * X.P + v / X.R] > 0; }
};

// ---------------------------------------------------------------------------------------
// 1) Frontier searches over the canonical assignment tree (state_space.py).
// ---------------------------------------------------------------------------------------
struct TNode { int parent; int value; int depth; long long g; };

static std::string frontier_search(Ctx& X, const std::string& algo) {
    const int n = X.L;
    const bool informed = algo == "astar_informed" || algo == "greedy_informed";
    const bool goal_on_generate = algo == "bfs";
    std::vector<TNode> nodes;
    nodes.reserve(1 << 16);
    nodes.push_back({-1, -1, 0, 0});
    // sorted values per course for the informed heuristic: (edge cost, value index)
    std::vector<std::vector<int>> sorted_vals(X.C);
    for (int c = 0; c < X.C; ++c) {
        int l0 = X.I.course_lectures[c].empty() ? -1 : X.I.course_lectures[c][0];
        if (l0 < 0) continue;
        auto& sv = sorted_vals[c];
        std::vector<int> idx(X.dom[l0].size());
        std::iota(idx.begin(), idx.end(), 0);
        std::stable_sort(idx.begin(), idx.end(), [&](int a, int b) {
            return X.over[c * X.R + X.dom[l0][a] % X.R] < X.over[c * X.R + X.dom[l0][b] % X.R];
        });
        for (int i : idx) sv.push_back(X.dom[l0][i]);
    }
    const long long INF = std::numeric_limits<long long>::max();
    unsigned long long counter = 0;
    struct HeapItem { long long key; unsigned long long cnt; int node; };
    auto cmp = [](const HeapItem& a, const HeapItem& b) { return a.key != b.key ? a.key > b.key : a.cnt > b.cnt; };
    std::priority_queue<HeapItem, std::vector<HeapItem>, decltype(cmp)> heap(cmp);
    std::deque<int> fifo;
    std::vector<int> stack;
    auto push = [&](int id, long long h) {
        if (algo == "bfs") fifo.push_back(id);
        else if (algo == "dfs") stack.push_back(id);
        else {
            long long key = algo == "ucs" ? nodes[id].g
                          : algo == "greedy_informed" ? h
                          : (h == INF ? INF : nodes[id].g + h);
            heap.push({key, counter++, id});
        }
    };
    auto fsize = [&]() -> size_t { return algo == "bfs" ? fifo.size() : algo == "dfs" ? stack.size() : heap.size(); };
    auto pop = [&]() -> int {
        int id;
        if (algo == "bfs") { id = fifo.front(); fifo.pop_front(); }
        else if (algo == "dfs") { id = stack.back(); stack.pop_back(); }
        else { id = heap.top().node; heap.pop(); }
        return id;
    };
    // partial-assignment context, rebuilt once per expansion
    Occ occ(X);
    std::vector<int> path(n, -1);
    auto final_term = [&](const std::vector<int>& full) {
        SoftBreakdown b = X.parts(full);
        return (long long)b.total() - b.room_capacity;
    };
    // h for child = parent assignment + (lc, cv) at depth d
    std::vector<long long> course_min(X.C);
    std::vector<int> course_stamp(X.C, -1);
    int stamp = 0;
    auto heuristic = [&](int d, int cl, int cv) -> long long {
        ++stamp;
        long long total = 0;
        int cp = cv / X.R, cr = cv % X.R, cc = X.lc[cl];
        for (int j = d; j < n; ++j) {
            int c = X.lc[j];
            if (course_stamp[c] != stamp) {
                course_stamp[c] = stamp;
                long long m = INF;
                for (int v : sorted_vals[c]) {
                    X.tick();
                    int p = v / X.R;
                    if (occ.clashes(j, v)) continue;
                    if (p == cp && (v % X.R == cr || X.conf(c, cc))) continue;
                    m = X.over[c * X.R + v % X.R];
                    break;
                }
                course_min[c] = m;
            }
            if (course_min[c] == INF) return INF;
            total += course_min[c];
        }
        return total;
    };
    long long h_root = 0;
    if (informed) {
        // root: no assignment; reuse heuristic with a dummy child that blocks nothing
        ++stamp;
        long long total = 0;
        for (int j = 0; j < n && total != INF; ++j) {
            int c = X.lc[j];
            if (course_stamp[c] != stamp) {
                course_stamp[c] = stamp;
                course_min[c] = sorted_vals[c].empty() ? INF : X.over[c * X.R + sorted_vals[c][0] % X.R];
            }
            total = course_min[c] == INF ? INF : total + course_min[c];
        }
        h_root = total;
    }
    if (n == 0) return "goal";
    push(0, h_root);
    std::vector<int> full(n);
    while (fsize()) {
        X.tick();
        int id = pop();
        if (nodes[id].depth == n) {  // goal test on removal
            for (int k = id, d = n - 1; d >= 0; k = nodes[k].parent, --d) full[d] = nodes[k].value;
            X.record(full, X.cost(full));
            return (algo == "ucs" || algo == "astar_informed") ? "optimal_goal" : "goal";
        }
        // rebuild partial assignment of this node
        int d = nodes[id].depth;
        for (int k = id, i = d - 1; i >= 0; k = nodes[k].parent, --i) path[i] = nodes[k].value;
        std::fill(occ.room.begin(), occ.room.end(), 0);
        std::fill(occ.block.begin(), occ.block.end(), 0);
        for (int i = 0; i < d; ++i) occ.add(i, path[i], 1);
        std::vector<std::pair<int, long long>> children;
        for (int v : X.dom[d]) {
            X.tick();
            if (occ.clashes(d, v)) continue;
            long long g = nodes[id].g + X.over[X.lc[d] * X.R + v % X.R];
            if (d + 1 == n) {
                for (int i = 0; i < d; ++i) full[i] = path[i];
                full[d] = v;
                g += final_term(full);
            }
            nodes.push_back({id, v, d + 1, g});
            int cid = (int)nodes.size() - 1;
            if ((nodes.size() & 4095) == 0) X.check_mem();
            if (goal_on_generate && d + 1 == n) {
                for (int i = 0; i < d; ++i) full[i] = path[i];
                full[d] = v;
                X.record(full, X.cost(full));
                return "goal";
            }
            long long h = informed ? heuristic(d + 1, d, v) : 0;
            children.push_back({cid, h});
        }
        if (algo == "dfs") for (auto it = children.rbegin(); it != children.rend(); ++it) push(it->first, it->second);
        else for (auto& ch : children) push(ch.first, ch.second);
    }
    return "exhausted";
}

// ---------------------------------------------------------------------------------------
// 2) Recursive CSP: core.solve (baseline / enhanced) and extended csp_* (LCV, MAC).
// ---------------------------------------------------------------------------------------
struct CSP {
    Ctx& X;
    bool mrv, fc, lcv, mac;
    int W;                                   // words per domain bitset
    std::vector<uint64_t> bits;              // L*W
    std::vector<int> size, pcnt;             // L, L*P
    std::vector<std::pair<int, int>> trail;  // removed (lecture, value)
    std::vector<int> val;                    // assigned value or -1
    std::vector<char> universal;             // neighbour of every other lecture
    std::vector<std::vector<int>> nbr;       // explicit neighbours when not universal
    Occ occ;
    int unassigned;
    long long nodes = 0, backtracks = 0;

    CSP(Ctx& x, bool mrv_, bool fc_, bool lcv_, bool mac_)
        : X(x), mrv(mrv_), fc(fc_), lcv(lcv_), mac(mac_), occ(x) {
        W = (X.V + 63) / 64;
        bits.assign(X.L * W, 0); size.assign(X.L, 0); pcnt.assign(X.L * X.P, 0);
        for (int l = 0; l < X.L; ++l)
            for (int v : X.dom[l]) { bits[l * W + v / 64] |= 1ULL << (v % 64); ++size[l]; ++pcnt[l * X.P + v / X.R]; }
        val.assign(X.L, -1);
        unassigned = X.L;
        // neighbours: same teacher/course/curriculum or a shared possible room
        universal.assign(X.L, 0);
        nbr.resize(X.L);
        for (int a = 0; a < X.L; ++a) {
            bool all = true;
            for (int b = 0; b < X.L; ++b) {
                if (a == b) continue;
                bool nb = X.conf(X.lc[a], X.lc[b]) || (!X.dom[a].empty() && !X.dom[b].empty());
                if (nb) nbr[a].push_back(b); else all = false;
            }
            universal[a] = all;
        }
    }
    bool has(int l, int v) const { return bits[l * W + v / 64] >> (v % 64) & 1ULL; }
    void remove(int l, int v) {
        bits[l * W + v / 64] &= ~(1ULL << (v % 64)); --size[l]; --pcnt[l * X.P + v / X.R];
        trail.push_back({l, v});
    }
    void undo(size_t mark) {
        while (trail.size() > mark) {
            auto [l, v] = trail.back(); trail.pop_back();
            bits[l * W + v / 64] |= 1ULL << (v % 64); ++size[l]; ++pcnt[l * X.P + v / X.R];
        }
    }
    std::vector<int> values_of(int l) const {
        std::vector<int> out;
        for (int w = 0; w < W; ++w) {
            uint64_t b = bits[l * W + w];
            while (b) { int t = __builtin_ctzll(b); out.push_back(w * 64 + t); b &= b - 1; }
        }
        return out;
    }
    int degree(int i) const {
        if (universal[i]) return unassigned - 1;
        int d = 0;
        for (int j : nbr[i]) d += val[j] < 0;
        return d;
    }
    int select() const {
        int best = -1, bs = 0, bd = 0;
        for (int i = 0; i < X.L; ++i) {
            if (val[i] >= 0) continue;
            if (!mrv) return i;  // baseline: file order
            int s = size[i], d = degree(i);
            if (best < 0 || s < bs || (s == bs && d > bd)) { best = i; bs = s; bd = d; }
        }
        return best;
    }
    // number of values of j that clash with (i, a)
    int clash_count(int i, int a, int j) const {
        int p = a / X.R;
        if (X.conf(X.lc[i], X.lc[j])) return pcnt[j * X.P + p];
        return has(j, a) ? 1 : 0;
    }
    // AC-3 over all ordered pairs; assigned variables keep singleton domains.
    bool ac3() {
        std::deque<std::pair<int, int>> q;
        std::vector<char> inq(X.L * X.L, 0);
        for (int i = 0; i < X.L; ++i)
            for (int j = 0; j < X.L; ++j)
                if (i != j) { q.push_back({i, j}); inq[i * X.L + j] = 1; }
        while (!q.empty()) {
            X.tick();
            auto [i, j] = q.front(); q.pop_front(); inq[i * X.L + j] = 0;
            // a in D_i has no support iff every b in D_j clashes with a
            bool cf = X.conf(X.lc[i], X.lc[j]);
            std::vector<int> drop;
            if (cf) {
                for (int p = 0; p < X.P; ++p)
                    if (pcnt[j * X.P + p] == size[j] && size[j] > 0)
                        for (int r = 0; r < X.R; ++r) if (has(i, p * X.R + r)) drop.push_back(p * X.R + r);
            } else if (size[j] == 1) {
                int b = values_of(j)[0];
                if (has(i, b)) drop.push_back(b);
            }
            if (drop.empty()) continue;
            for (int v : drop) remove(i, v);
            if (size[i] == 0) return false;
            for (int k = 0; k < X.L; ++k)
                if (k != i && k != j && !inq[k * X.L + i]) { q.push_back({k, i}); inq[k * X.L + i] = 1; }
        }
        return true;
    }
    bool search() {
        X.tick();
        if (unassigned == 0) {
            X.record(val, X.cost(val));
            return true;
        }
        int sid = select();
        std::vector<int> values = mrv ? values_of(sid) : X.dom[sid];
        if (lcv) {
            std::vector<long long> impact(X.V, 0);
            for (int a : values) {
                long long s = 0;
                for (int j = 0; j < X.L; ++j) if (j != sid && val[j] < 0) s += clash_count(sid, a, j);
                impact[a] = s;
            }
            std::stable_sort(values.begin(), values.end(), [&](int a, int b) { return impact[a] < impact[b]; });
        }
        for (int a : values) {
            X.tick();
            ++nodes;
            if (occ.clashes(sid, a)) continue;
            size_t mark = trail.size();
            val[sid] = a; occ.add(sid, a, 1); --unassigned;
            bool viable = true;
            if (fc) {
                for (int v : values_of(sid)) if (v != a) remove(sid, v);  // child[i] = [a]
                int p = a / X.R;
                for (int j = 0; j < X.L && viable; ++j) {
                    if (j == sid || val[j] >= 0) continue;
                    if (X.conf(X.lc[sid], X.lc[j])) {
                        for (int r = 0; r < X.R; ++r) if (has(j, p * X.R + r)) remove(j, p * X.R + r);
                    } else if (has(j, a)) remove(j, a);
                    if (size[j] == 0) viable = false;
                }
                if (viable && mac) viable = ac3();
            }
            if (viable && search()) return true;
            undo(mark);
            val[sid] = -1; occ.add(sid, a, -1); ++unassigned;
        }
        ++backtracks;
        return false;
    }
};

// core.improve_schedule (mine) / csp_direct_ls LS (Trung Anh): first improvement, one move
// per pass, max 10 passes; single moves first, then swaps.
static long long improve(Ctx& X, std::vector<int>& cur, long long& moves) {
    long long best = X.cost(cur);
    Occ occ(X);
    for (int l = 0; l < X.L; ++l) occ.add(l, cur[l], 1);
    for (int pass = 0; pass < 10; ++pass) {
        bool changed = false;
        for (int l = 0; l < X.L && !changed; ++l) {
            for (int v : X.dom[l]) {
                X.tick();
                if (v == cur[l]) continue;
                occ.add(l, cur[l], -1);
                bool ok = !occ.clashes(l, v);
                occ.add(l, cur[l], 1);
                if (!ok) continue;
                int old = cur[l];
                cur[l] = v;
                long long c = X.cost(cur);
                if (c < best) {
                    occ.add(l, old, -1); occ.add(l, v, 1);
                    best = c; ++moves; changed = true;
                    X.history.push_back({X.elapsed(), (int)c});
                    break;
                }
                cur[l] = old;
            }
        }
        if (!changed) {
            for (int a = 0; a < X.L && !changed; ++a)
                for (int b = a + 1; b < X.L; ++b) {
                    X.tick();
                    int va = cur[a], vb = cur[b];
                    if (!X.avail(a, vb / X.R) || !X.avail(b, va / X.R)) continue;
                    occ.add(a, va, -1); occ.add(b, vb, -1);
                    bool ok = !occ.clashes(a, vb) && !occ.clashes(b, va) && !X.clash(a, vb, b, va);
                    occ.add(a, va, 1); occ.add(b, vb, 1);
                    if (!ok) continue;
                    cur[a] = vb; cur[b] = va;
                    long long c = X.cost(cur);
                    if (c < best) {
                        occ.add(a, va, -1); occ.add(b, vb, -1); occ.add(a, vb, 1); occ.add(b, va, 1);
                        best = c; ++moves; changed = true;
                        X.history.push_back({X.elapsed(), (int)c});
                        break;
                    }
                    cur[a] = va; cur[b] = vb;
                }
        }
        if (!changed) break;
    }
    return best;
}

// ---------------------------------------------------------------------------------------
// 3) repair.repair_schedule with previous = {}: B&B on utility (current_bnb_empty_previous).
// ---------------------------------------------------------------------------------------
struct BnB {
    Ctx& X;
    Occ occ;
    std::vector<int> val, sid_rank, vorder;  // vorder: values ordered by (day, period, room_id)
    long long fixed = 0;
    int assigned = 0;
    long long backtracks = 0, prunes = 0, attempts = 0;
    explicit BnB(Ctx& x) : X(x), occ(x), val(x.L, -1) {
        // session ids are f"{course}#{k}"; sort lexicographically as Python does
        std::vector<std::string> sid(X.L);
        for (int l = 0; l < X.L; ++l)
            sid[l] = X.I.courses[X.lc[l]].course_id + "#" + std::to_string(X.I.lectures[l].order_in_course + 1);
        std::vector<int> idx(X.L);
        std::iota(idx.begin(), idx.end(), 0);
        std::sort(idx.begin(), idx.end(), [&](int a, int b) { return sid[a] < sid[b]; });
        sid_rank.assign(X.L, 0);
        for (int k = 0; k < X.L; ++k) sid_rank[idx[k]] = k;
        std::vector<int> rr(X.R);
        std::iota(rr.begin(), rr.end(), 0);
        std::sort(rr.begin(), rr.end(), [&](int a, int b) { return X.I.rooms[a].room_id < X.I.rooms[b].room_id; });
        std::vector<int> rrank(X.R);
        for (int k = 0; k < X.R; ++k) rrank[rr[k]] = k;
        vorder.assign(X.V, 0);  // rank of value under (p, room_id)
        for (int p = 0; p < X.P; ++p)
            for (int r = 0; r < X.R; ++r) vorder[p * X.R + r] = p * X.R + rrank[r];
    }
    void search() {
        X.tick();
        if (assigned == X.L) {
            long long c = X.cost(val);
            if (X.best_cost < 0 || c < X.best_cost) X.record(val, c);
            return;
        }
        if (X.best_cost >= 0 && fixed >= X.best_cost) { ++prunes; return; }
        int sid = -1;
        size_t bsz = 0;
        std::vector<int> bvals;
        std::vector<int> viable;
        for (int l = 0; l < X.L; ++l) {
            if (val[l] >= 0) continue;
            viable.clear();
            for (int v : X.dom[l]) { X.tick(); if (!occ.clashes(l, v)) viable.push_back(v); }
            if (viable.empty()) { ++backtracks; return; }
            if (sid < 0 || viable.size() < bsz || (viable.size() == bsz && sid_rank[l] < sid_rank[sid])) {
                sid = l; bsz = viable.size(); bvals = viable;
            }
        }
        std::sort(bvals.begin(), bvals.end(), [&](int a, int b) { return vorder[a] < vorder[b]; });
        for (int v : bvals) {
            X.tick();
            ++attempts;
            val[sid] = v; occ.add(sid, v, 1); ++assigned;
            fixed += X.over[X.lc[sid] * X.R + v % X.R];
            search();
            fixed -= X.over[X.lc[sid] * X.R + v % X.R];
            val[sid] = -1; occ.add(sid, v, -1); --assigned;
        }
    }
};

// ---------------------------------------------------------------------------------------
// 4) Incomplete methods of extended.py and generate-and-test.
// ---------------------------------------------------------------------------------------
using Key = std::pair<long long, long long>;

struct Local {
    Ctx& X;
    std::mt19937_64 rng;
    int n;
    Local(Ctx& x, uint64_t seed) : X(x), rng(seed), n(x.L) {}
    int randint(int k) { return (int)(rng() % (uint64_t)k); }
    double rand01() { return std::uniform_real_distribution<double>(0.0, 1.0)(rng); }
    std::vector<int> random_state() {
        std::vector<int> s(n);
        for (int i = 0; i < n; ++i) s[i] = X.dom[i][randint((int)X.dom[i].size())];
        return s;
    }
    // neighbours(values): single moves in domain order, then swaps (i, j < i)
    template <class F>
    bool for_neighbours(const std::vector<int>& v, F&& f) {
        std::vector<int> c = v;
        for (int i = 0; i < n; ++i)
            for (int s : X.dom[i]) {
                X.tick();
                if (s == v[i]) continue;
                c[i] = s;
                bool stop = f(c);
                c[i] = v[i];
                if (stop) return true;
            }
        for (int i = 0; i < n; ++i)
            for (int j = 0; j < i; ++j) {
                X.tick();
                if (v[i] != v[j] && X.avail(i, v[j] / X.R) && X.avail(j, v[i] / X.R)) {
                    c[i] = v[j]; c[j] = v[i];
                    bool stop = f(c);
                    c[i] = v[i]; c[j] = v[j];
                    if (stop) return true;
                }
            }
        return false;
    }
    void hill_climbing(int restarts, int max_steps) {
        for (int rs = 0; rs < restarts; ++rs) {
            auto cur = random_state();
            Key key = X.evaluate(cur);
            for (int step = 0; step < max_steps; ++step) {
                bool moved = for_neighbours(cur, [&](const std::vector<int>& ch) {
                    Key k = X.evaluate(ch);
                    if (k < key) { cur = ch; key = k; return true; }
                    return false;
                });
                if (!moved) break;
            }
        }
    }
    void annealing_or_minconf(bool sa, int restarts, int max_steps, double T0, double cooling) {
        std::vector<int> mutable_;
        for (int i = 0; i < n; ++i) if (X.dom[i].size() > 1) mutable_.push_back(i);
        double scale0 = std::max<long long>(1, (long long)n * (n - 1) / 2);
        double scale1 = std::max<long long>(1, X.upper_utility());
        for (int rs = 0; rs < restarts; ++rs) {
            auto cur = random_state();
            Key key = X.evaluate(cur);
            for (int step = 0; step < max_steps; ++step) {
                X.tick();
                if (mutable_.empty()) break;
                if (!sa) {  // min-conflicts
                    std::vector<int> conflicted;
                    for (int i : mutable_) {
                        bool any = false;
                        for (int j = 0; j < n && !any; ++j) if (j != i && X.clash(i, cur[i], j, cur[j])) any = true;
                        if (any) conflicted.push_back(i);
                    }
                    auto& pool = conflicted.empty() ? mutable_ : conflicted;
                    int i = pool[randint((int)pool.size())];
                    std::vector<std::pair<Key, int>> ranked;
                    int old = cur[i];
                    for (int a : X.dom[i]) { cur[i] = a; ranked.push_back({X.evaluate(cur), a}); }
                    Key mn = ranked[0].first;
                    for (auto& kv : ranked) mn = std::min(mn, kv.first);
                    std::vector<int> ties;
                    for (auto& kv : ranked) if (kv.first == mn) ties.push_back(kv.second);
                    (void)old;
                    cur[i] = ties[randint((int)ties.size())];
                    key = mn;
                } else {
                    int i = mutable_[randint((int)mutable_.size())];
                    int a = X.dom[i][randint((int)X.dom[i].size())];
                    int old = cur[i];
                    cur[i] = a;
                    Key ck = X.evaluate(cur);
                    double delta = 0.0;
                    if (key.first != ck.first) delta = double(ck.first - key.first) / scale0;
                    else if (key.second != ck.second) delta = double(ck.second - key.second) / scale1;
                    double temp = std::max(1e-12, T0 * std::pow(cooling, step));
                    if (delta <= 0 || rand01() < std::exp(-delta / temp)) key = ck;
                    else cur[i] = old;
                }
            }
        }
    }
    void local_beam(int width, int max_steps) {
        std::vector<std::pair<Key, std::vector<int>>> beam;
        for (int k = 0; k < width; ++k) {  // dict.fromkeys: distinct initial states
            auto s = random_state();
            bool dup = false;
            for (auto& b : beam) if (b.second == s) dup = true;
            if (!dup) beam.push_back({X.evaluate(s), s});
        }
        for (int step = 0; step < max_steps; ++step) {
            X.tick();
            std::vector<std::pair<std::vector<int>, Key>> sel;  // insertion-ordered dict
            auto offer = [&](const std::vector<int>& v, Key key) {
                for (auto& s : sel) if (s.first == v) return;
                if ((int)sel.size() < width) { sel.push_back({v, key}); return; }
                size_t worst = 0;
                for (size_t t = 1; t < sel.size(); ++t) if (sel[t].second > sel[worst].second) worst = t;
                if (key < sel[worst].second) { sel.erase(sel.begin() + worst); sel.push_back({v, key}); }
            };
            for (auto& [k, v] : beam) {
                offer(v, k);
                for_neighbours(v, [&](const std::vector<int>& ch) { offer(ch, X.evaluate(ch)); return false; });
            }
            bool same = sel.size() == beam.size();
            for (auto& s : sel) {
                bool found = false;
                for (auto& b : beam) if (b.second == s.first) { found = true; break; }
                same = same && found;
            }
            if (same) break;
            beam.clear();
            for (auto& s : sel) beam.push_back({s.second, s.first});
        }
    }
    void genetic(int pop_size, int max_steps, double mutation) {
        std::vector<std::pair<Key, std::vector<int>>> pop;
        for (int k = 0; k < pop_size; ++k) { auto s = random_state(); pop.push_back({X.evaluate(s), s}); }
        auto tournament = [&]() -> const std::vector<int>& {
            int b = randint(pop_size);
            for (int t = 0; t < 2; ++t) { int c = randint(pop_size); if (pop[c].first < pop[b].first) b = c; }
            return pop[b].second;
        };
        for (int step = 0; step < max_steps; ++step) {
            X.tick();
            std::vector<std::pair<Key, std::vector<int>>> off;
            size_t bi = 0;
            for (size_t t = 1; t < pop.size(); ++t) if (pop[t].first < pop[bi].first) bi = t;
            off.push_back(pop[bi]);
            while ((int)off.size() < pop_size) {
                const auto& a = tournament();
                const auto& b = tournament();
                int cut = randint(n + 1);
                std::vector<int> child(n);
                for (int i = 0; i < n; ++i) child[i] = i < cut ? a[i] : b[i];
                for (int i = 0; i < n; ++i) {
                    X.tick();
                    if (rand01() < mutation) child[i] = X.dom[i][randint((int)X.dom[i].size())];
                }
                off.push_back({X.evaluate(child), child});
            }
            pop.swap(off);
        }
    }
};

static std::string generate_and_test(Ctx& X) {
    int n = X.L;
    std::vector<int> idx(n, 0), v(n);
    for (int i = 0; i < n; ++i) v[i] = X.dom[i][0];
    while (true) {
        if (X.evaluate(v).first == 0) return "goal";
        int k = n - 1;  // itertools.product: last position varies fastest
        while (k >= 0 && ++idx[k] == (int)X.dom[k].size()) { idx[k] = 0; v[k] = X.dom[k][0]; --k; }
        if (k < 0) return "exhausted";
        v[k] = X.dom[k][idx[k]];
    }
}

// ---------------------------------------------------------------------------------------
int main(int argc, char** argv) {
    std::string algo;
    double memory_mb = 512;
    std::vector<char*> rest{argv[0]};
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--algo" && i + 1 < argc) algo = argv[++i];
        else if (a == "--memory-mb" && i + 1 < argc) memory_mb = std::stod(argv[++i]);
        else rest.push_back(argv[i]);
    }
    CLIArgs args = parse_cli((int)rest.size(), rest.data());
    Instance inst = Instance::load(args.input);
    Ctx X(inst, args.time_limit, (size_t)(memory_mb * 1024 * 1024));
    X.stop_first = args.stop_first;
    std::string term = "local_search_finished";
    long long nodes = 0, backtracks = 0, moves = 0;
    bool complete = false;  // search finished without budget stop (proof-capable methods)
    bool proof_capable = false;
    try {
        bool empty = false;
        for (int l = 0; l < X.L; ++l) empty = empty || X.dom[l].empty();
        if (algo == "bfs" || algo == "dfs" || algo == "ucs" || algo == "astar_informed" || algo == "greedy_informed") {
            proof_capable = true;
            term = frontier_search(X, algo);
            complete = true;
        } else if (empty && algo != "current_bnb_empty_previous") {
            proof_capable = true; complete = true; term = "exhausted";
        } else if (algo == "generate_and_test") {
            proof_capable = true;
            term = generate_and_test(X);
            complete = true;
        } else if (algo == "current_feasibility" || algo == "current_feasibility_baseline" ||
                   algo == "current_with_local_improvement" || algo == "csp_direct_ls" ||
                   algo.rfind("csp_", 0) == 0) {
            proof_capable = true;
            bool base = algo == "current_feasibility_baseline";
            CSP s(X, !base, !base, algo.find("lcv") != std::string::npos, algo.find("mac") != std::string::npos);
            bool found = (!s.mac || s.ac3()) && s.search();
            nodes = s.nodes; backtracks = s.backtracks;
            complete = true;
            term = found ? "goal" : "exhausted";
            if (found && (algo == "current_with_local_improvement" || algo == "csp_direct_ls") && !X.stop_first) {
                std::vector<int> cur = X.best;
                try {
                    improve(X, cur, moves);
                    term = "local_search_finished";
                } catch (Timeout&) { term = "time_limit"; }
                X.best = cur; X.best_cost = X.cost(cur);
            }
        } else if (algo == "current_bnb_empty_previous") {
            proof_capable = true;
            BnB b(X);
            b.search();
            nodes = b.attempts; backtracks = b.backtracks;
            complete = true;
            term = X.best_cost >= 0 ? "optimal_goal" : "exhausted";
        } else {
            Local lo(X, args.seed);
            if (algo == "hill_climbing") lo.hill_climbing(10, 10000);
            else if (algo == "simulated_annealing") lo.annealing_or_minconf(true, 10, 10000, 1.0, 0.995);
            else if (algo == "min_conflicts") lo.annealing_or_minconf(false, 10, 10000, 1.0, 0.995);
            else if (algo == "local_beam") lo.local_beam(10, 10000);
            else if (algo == "genetic_algorithm") lo.genetic(30, 10000, 0.1);
            else { std::cerr << "unknown --algo " << algo << "\n"; return 2; }
        }
    } catch (Timeout&) { term = "time_limit"; complete = false; }
    catch (MemLimit&) { term = "memory_limit"; complete = false; }
    catch (StopFirst&) { term = "goal"; complete = false; }

    bool found = X.best_cost >= 0;
    std::string status;
    if (term == "memory_limit" && !found) status = "MEMORY";
    else if (found && term == "optimal_goal" && complete) status = "OPTIMAL";
    else if (found) status = "FEASIBLE";
    else if (proof_capable && complete && term == "exhausted") status = "UNSAT";
    else if (term == "time_limit") status = "TIMEOUT";
    else status = "NO_SOLUTION";
    SoftBreakdown bd;
    std::vector<int> lp(X.L, -1), lr(X.L, -1);
    if (found) {
        bd = X.parts(X.best);
        for (int l = 0; l < X.L; ++l) { lp[l] = X.best[l] / X.R; lr[l] = X.best[l] % X.R; }
        write_sol_file(args.out_sol, inst, lp, lr);
    }
    write_meta_json(args.out_meta, algo, inst.name, args.seed, 1, status, found, found ? 0 : X.L,
                    found ? bd.total() : 0, found, bd, X.elapsed(), 0.0, X.first_time, X.first_time >= 0,
                    nodes + moves, backtracks, 0, X.history);
    std::cout << algo << " " << inst.name << " status=" << status << " term=" << term
              << " cost=" << (found ? std::to_string(bd.total()) : "-") << " t=" << X.elapsed() << "\n";
    return 0;
}
