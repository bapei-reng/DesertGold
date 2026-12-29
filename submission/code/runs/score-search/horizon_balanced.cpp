// Time-bounded Bellman search on the public map. No simulator, seed or RNG.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace {
constexpr int HOME = 0, MINE = 48, DIG = 49, EXIT = 50, SETTLE = 51;
constexpr float LOSS = -1e7f;
constexpr int F = 64, W = 26, G = 7, K = 3;
int level(int i) { return i / 7 + i % 7; }
int zone(int i) { return 2 * (i >= 21) + (i % 7 >= 4); }
struct Node {
    float u[3]; // maximal continuation given today's weather
    uint32_t age = 0;
    int8_t action[3];
};
struct Search {
    std::vector<Node> cache;
    int map[49]; // -1 blocked, 1 oasis, 2 pass, 3 village
    std::vector<int> near[49];
    float mat[3][3], two[3][3], prior[3], arrival, goldBonus, death;
    // Two tables share the same terrain. A village purchase transitions
    // to the plain table, so the budget cannot be spent twice.
    int detour, tent, budget = 0;
    Search *spent = nullptr;
    uint32_t age = 0;
    Search() : cache(49 * (G + 1) * K * F * W) {}
    void init(const int *terrain, const int *matrix, float reward, float bonus, float penalty,
              int extra, int gear) {
        ++age;
        arrival = reward;
        goldBonus = bonus;
        death = -10000 - penalty;
        detour = extra;
        tent = gear;
        std::copy(terrain, terrain + 49, map);
        for (int i = 0; i < 49; ++i) {
            near[i].clear();
            for (int j : {i + 7, i + 1, i - 1, i - 7})
                if (j >= 0 && j < 49 && std::abs(i % 7 - j % 7) <= 1 && map[j] >= 0)
                    near[i].push_back(j);
        }
        for (int i = 0; i < 3; ++i)
            for (int j = 0; j < 3; ++j)
                mat[i][j] = matrix[3 * i + j] / 20.f;
        for (int i = 0; i < 3; ++i)
            for (int j = 0; j < 3; ++j) {
                two[i][j] = 0;
                for (int k = 0; k < 3; ++k)
                    two[i][j] += mat[i][k] * mat[k][j];
            }
        // On crossing zones approximate the target's weather by its long-run distribution.
        for (float &v : prior)
            v = 1.f / 3;
        for (int i = 0; i < 24; ++i) {
            float tmp[3] = {};
            for (int j = 0; j < 3; ++j)
                for (int k = 0; k < 3; ++k)
                    tmp[j] += prior[k] * mat[k][j];
            std::copy(tmp, tmp + 3, prior);
        }
    }

    // phase 0 outward; phase 1+g returning with g lots. A step against
    // the direction of travel costs one two-move detour. Thus a complete
    // trip settles on day 29 + 2*k + g (the two passes are crossed twice).
    Node &value(int pos, int phase, int k, int food, int water, float *details = nullptr) {
        int index = ((((phase * K + k) * 49 + pos) * F + food) * W + water);
        Node &r = cache[index];
        if (r.age == age && !details)
            return r;
        r.age = age;
        int d = level(pos), gold = std::max(phase - 1, 0);
        bool returning = phase > 0;
        if (pos == HOME && returning) {
            int day = 29 + 2 * k + gold;
            float v = gold ? gold * 50 * (100 - 10 * (day - 29)) + goldBonus : 0.f;
            for (int t = 0; t < 3; ++t) {
                r.u[t] = v;
                r.action[t] = SETTLE;
            }
            return r;
        }
        for (int t = 0; t < 3; ++t) {
            r.u[t] = LOSS;
            r.action[t] = -1;
        }
        auto offer = [&](int t, int action, float score) {
            if (details && action < 52)
                details[3 * action + t] = score;
            if (score > r.u[t] + .001f) {
                r.u[t] = score;
                r.action[t] = action;
            }
        };
        if (map[pos] == 3 && budget) {
            // Code 52+w means buy w waters, then fill residual room with food.
            int room = 960 - 140 * tent - food * 10 - water * 25 - 50 * gold;
            for (int w = 0; w <= std::min({budget / 50, 25 - water, room / 25}); ++w) {
                int f = std::min({(budget - 50 * w) / 20, (room - 25 * w) / 10, F - 1 - food});
                if (f + w == 0)
                    continue;
                Node &future = spent->value(pos, phase, k, food + f, water + w);
                for (int t = 0; t < 3; ++t)
                    offer(t, 52 + w, future.u[t] - 50 * w - 20 * f);
            }
        }
        if (!returning && d >= 7) {
            Node &back = value(pos, 1, k, food, water);
            for (int t = 0; t < 3; ++t)
                offer(t, EXIT, back.u[t]);
        }
        if (pos == MINE && !returning)
            return r;
        if (pos == MINE && returning && gold < 6 && 2 * k + gold < 6 &&
            food * 10 + water * 25 + gold * 50 + 140 * tent + 40 <= 950) {
            for (int t = 0; t < 3; ++t) {
                float v = after(pos, phase + 1, k, food, water, t, 2);
                offer(t, DIG, v);
            }
        }
        for (int j : near[pos]) {
            if (returning && j == MINE)
                continue;
            if (!returning && j == HOME)
                continue;
            int extra = (level(j) > d) == returning;
            // No circling to use up time. Only detour toward a water stop
            // or rejoin the main corridor immediately after a stop.
            if (extra && (k >= detour || 2 * (k + 1) + gold > 6 || (map[j] != 1 && map[pos] != 1) ||
                          map[j] == 2 || map[pos] == 2 || j == MINE))
                continue;
            float u[3];
            for (int t = 0; t < 3; ++t)
                u[t] = after(j, phase, k + extra, food, water, t, 1);
            float marginal = prior[0] * u[0] + prior[1] * u[1] + prior[2] * u[2];
            for (int t = 0; t < 3; ++t)
                offer(t, j, zone(pos) == zone(j) ? u[t] : marginal);
        }
        // A dead end in the search is a loss, never a free timeout.
        for (int t = 0; t < 3; ++t)
            if (r.action[t] < 0)
                r.u[t] = death;
        return r;
    }

    float after(int pos, int phase, int k, int food, int water, int t, int factor) {
        food -= factor * (1 + (t == 2));
        water -= factor * (1 + 2 * (t == 1 && !tent));
        if (food <= 0 || water <= 0)
            return death;
        if (map[pos] == 1)
            water = std::min(25, (960 - 140 * tent - 10 * food - 50 * std::max(phase - 1, 0)) / 25);
        bool reached = pos == MINE && !phase;
        Node &v = value(pos, reached ? 1 : phase, k, food, water);
        auto p = map[pos] == 2 ? two[t] : mat[t];
        return (reached ? arrival : 0) + p[0] * v.u[0] + p[1] * v.u[1] + p[2] * v.u[2];
    }
};
} // namespace
extern "C" {
void *create_policy() { return new Search(); }
void free_policy(void *ptr) { delete static_cast<Search *>(ptr); }
void configure(void *ptr, const int *map, const int *m, float arrival, float bonus, float penalty,
               int extra, int tent) {
    static_cast<Search *>(ptr)->init(map, m, arrival, bonus, penalty, extra, tent);
}
void decide(void *ptr, int pos, int phase, int k, int f, int w, int t, float *out) {
    std::fill(out, out + 160, LOSS);
    if (pos < 0 || pos >= 49 || phase < 0 || phase > G || k < 0 || k >= K || f < 1 || f >= F ||
        w < 1 || w >= W || t < 0 || t >= 3) {
        out[156] = -1;
        return;
    }
    Node &v = static_cast<Search *>(ptr)->value(pos, phase, k, f, w, out);
    out[156] = v.action[t];
    out[157] = v.u[t];
}
void reserve(void *ptr, void *plain, int budget) {
    auto a = static_cast<Search *>(ptr);
    a->budget = budget;
    a->spent = static_cast<Search *>(plain);
    ++a->age;
}
void pack(void *ptr, int initial, float cash, float *out) {
    auto a = static_cast<Search *>(ptr);
    float best = LOSS;
    for (int f = 27; f <= 59; ++f)
        for (int w = 2; w <= 25; ++w) {
            int money = 1040 - a->tent * 150 - f * 10 - w * 25;
            if (f * 10 + w * 25 > 960 - a->tent * 140) break;
            if (money < a->budget)
                break;
            Node &v = a->value(0, 0, 0, f, w);
            auto p = a->mat[initial];
            float score = p[0] * v.u[0] + p[1] * v.u[1] + p[2] * v.u[2] + money * cash;
            if (score > best) {
                best = score;
                out[0] = f;
                out[1] = w;
                out[2] = score;
            }
        }
}
}
