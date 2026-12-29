// Linear Approximate Q over travel options. No simulator calls, search over
// future states, precomputed action values, or access to the environment RNG.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>
namespace {
using namespace std;
constexpr int N = 8;
int level(int p) { return p % 7 + p / 7; }
int zone(int p) { return 2 * (p >= 21) + (p % 7 >= 4); }

// All shortest geometric paths, independent of the policy and the weather.
using Path = array<int, 13>;
void extend(vector<Path> &all, Path a, int d) {
    if (d == 7)
        all.push_back(a);
    if (d == 12) {
        all.push_back(a);
        return;
    }
    for (int j : {a[d] + 1, a[d] + 7}) {
        if (j > 48 || level(j) != d + 1 || j == 8 || j == 16 || j == 29 || j == 32 || j == 40 ||
            j == 41)
            continue;
        a[d + 1] = j;
        extend(all, a, d + 1);
    }
}
const vector<Path> paths = []() {
    vector<Path> v;
    extend(v, {}, 0);
    return v;
}();

// A marginal count histogram for a binary weather event, with a persistence
// correction. Used as a feature like a binomial CDF, never as a reward.
struct Count {
    double cdf[2][38][38] = {};
    double next[3];
    double rate;
    void init(double p, double repeat) {
        rate = p;
        double start = min(1., max(0., p * (1 - repeat) / (1 - p)));
        for (int first = 0; first < 2; first++) {
            double prev[38][2] = {};
            prev[0][0] = 1 - p;
            prev[0][1] = p;
            for (int n = 1; n <= 36; n++) {
                double sum = 0;
                for (int j = n; j >= 0; j--) {
                    double hit = j ? prev[j - 1][0] * start + prev[j - 1][1] * repeat : 0;
                    prev[j][0] = prev[j][0] * (1 - start) + prev[j][1] * (1 - repeat);
                    prev[j][1] = hit;
                    if (n == 1) {
                        prev[j][0] = !first && !j;
                        prev[j][1] = first && j;
                    }
                }
                for (int j = 0; j <= n; j++)
                    cdf[first][n][j] = sum += prev[j][0] + prev[j][1];
            }
        }
    }
    double enough(int n, int spare, int cost, int observed) const {
        if (spare < 0)
            return 0;
        if (spare >= cost * n)
            return 1;
        double p = observed < 0 ? rate : next[observed];
        return (1 - p) * cdf[0][n][spare / cost] + p * cdf[1][n][spare / cost];
    }
};
struct Option {
    int target, food, water, tent, addF, addW, stop, loads, goal;
    array<double, N> x;
    double q;
};
struct Leg {
    int target, shop, ns, stops[7]; // at most three oases in each direction
    bool operator==(const Leg &b) const {
        return target == b.target && shop == b.shop && ns == b.ns &&
               equal(stops, stops + ns, b.stops);
    }
};
struct Agent {
    int map[49];
    Count hot, storm;
    double w[N];
    int pos, day, food, water, gear, money, held, t, shopping, d;
    int compass_price = 100, tent_price = 400;
    int compass_weight = 100, tent_weight = 400;
    bool home, reached;
    int count;
    Option best, other, sample;
    mt19937 rng;
    bool explore;
    int supply_room(int tent) const {
        return 1000 - compass_weight - tent_weight * tent;
    }
    void consider(Option a) {
        a.q = 0;
        for (int i = 0; i < N; i++)
            a.q += a.x[i] * w[i];
        ++count;
        if (explore && rng() % count == 0)
            sample = a;
        if (a.q > best.q) {
            if (best.target != a.target)
                other = best;
            best = a;
        } else if (a.target != best.target && a.q > other.q)
            other = a;
    }
    // Resource coverage at a specified consumption threshold. A future
    // mining cycle adds two charges in the central gap between water stops.
    double coverage(const Leg &l, int loads, int n, int f, int b, int tent, int df, int dw,
                    int extra, double &pf) {
        int known =
            (day && zone(l.target) == zone(pos)) ? (l.target == 48 && pos == 48 ? 2 : 1) : 0;
        int observed = known && l.target != 46 && l.target != 47 ? t : -1;
        int wind = known * (t == 2), heat = 2 * known * (t == 1 && !tent);
        int shop = l.shop;
        if (shop > 12 - d)
            shop += 2 * extra;
        n += 2 * extra;
        pf = storm.enough(n - known, f + df - n - 1 - wind, 1, observed);
        if (shop > 0)
            pf = min(pf, storm.enough(shop - known, f - shop - 1 - wind, 1, observed));
        if (pf == 0)
            return 0;
        double pw = 1;
        int start = 0, stock = b;
        for (int k = 0; k <= l.ns; k++) {
            int end = k < l.ns ? l.stops[k] + 2 * extra * (l.stops[k] > 12 - d) : n;
            int len = end - start, obs = start ? 0 : known, penalty = start ? 0 : heat;
            bool visit = shop >= start && shop < end;
            int avail = stock;
            if (visit) {
                int left = max(
                    1, int(f - shop - storm.rate * max(0, shop - known) - (shop ? wind : 0) + .5));
                int gold = held + (shop > 12 - d ? loads + extra : 0);
                int limit = min(25, (supply_room(tent) - 10 * (left + df) - 50 * gold) / 25);
                // A village near a full oasis cannot add ten more waters.
                int used = shop - start + int((shop - start) * (tent ? 0 : 2 * hot.rate) + .5);
                avail += max(0, min(dw, limit - stock + used));
            }
            double p = hot.enough(len - obs, avail - len - 1 - penalty, tent ? 0 : 2,
                                  start ? -1 : observed);
            if (visit && shop > start)
                p = min(p, hot.enough(shop - start - obs, stock - (shop - start) - 1 - penalty,
                                      tent ? 0 : 2, start ? -1 : observed));
            pw *= p;
            if (pw == 0)
                return 0;
            if (end == n)
                break;
            int left = max(1, int(f + (shop >= 0 && shop < end ? df : 0) - end -
                                  storm.rate * (end - known) - wind + .5));
            int gold = held + (end > 12 - d ? loads + extra : 0);
            stock = min(25, (supply_room(tent) - 10 * left - 50 * gold) / 25);
            start = end;
        }
        return pw;
    }
    double cover(const Leg &l, int loads, int n, int f, int b, int tent, int df, int dw, int extra,
                 int cash) {
        double pf = 0;
        double pw = coverage(l, loads, n, f, b, tent, df, dw, extra, pf);
        double both = pf * pw;
        if (l.shop <= 0 || both < .001 || both > .999 || (!dw && !df))
            return both;
        // At a future village a cash reserve can cover either shortage.
        // Estimate the disjoint bands where the nominal split falls short.
        double flex = 0;
        int spare = min(15, cash);
        for (int shift : {-2, 2}) {
            int wf = dw + shift, ff = df + (spare - shift * 50) / 20;
            if (wf < 0 || ff < 0)
                continue;
            double alt_f = 0;
            double alt_w = coverage(l, loads, n, f, b, tent, ff, wf, extra, alt_f);
            flex += shift > 0 ? max(0., alt_w - pw) * min(alt_f, pf)
                              : max(0., alt_f - pf) * min(alt_w, pw);
        }
        return min(1., both + .85 * flex);
    }
    void score(const Leg &l, int goal, int loads, int n, int f, int b, int tent, int cash, int df,
               int dw) {
        int total = held + loads;
        auto p = [&](int k) { return cover(l, loads, n, f, b, tent, df, dw, k, cash); };
        double safe = p(0);
        // Slack features. At the mine a 'dig' option commits to exactly one
        // extraction. Further cycles are optional and never auto-executed.
        double one = 0, more = 0;
        if (goal == 12 && (pos != 48 || loads) && safe > 0) {
            for (int i = 1; i + total <= 5; i++) {
                double margin = p(i);
                if (margin <= 0)
                    break;
                if (!total && i == 1)
                    one = margin;
                else
                    more += margin * (11 - 2 * (i + total)) * .05;
            }
        }
        double sale = total * 50 * (100 - 10 * total) / 10000.;
        double reach = goal == 12 || reached;
        // A distant target still allows turning back before the passes.
        double exposure = (1 - safe) * (goal == 12 && d < 9 ? 1 - .82 * safe : 1);
        consider({l.target,
                  f,
                  b,
                  tent,
                  df,
                  dw,
                  l.shop,
                  loads,
                  goal,
                  {exposure, safe * (sale + cash / 10000.) + .45 * one + more,
                   safe * cash / 100000., safe, safe * reach, (safe * (total > 0) + one) * .32,
                   (1 - safe) * safe * .1, more * .05},
                  0});
    }
    void packs(const Leg &l, int goal, int loads, int n) {
        int step = l.shop;
        // One possible purchase per option; water and food counts are independent.
        int budget = step < 0 ? 0 : (day ? money : 540);
        for (int dw = 0; dw <= min(10, budget / 50); dw++) {
            int limit = min(24, (budget - dw * 50) / 20);
            for (int df = 0; df <= limit; df += (day ? 1 : 2)) {
                int cost = 20 * df + 50 * dw;
                if (step >= 0 && !cost)
                    continue;
                if (day) {
                    if (step == 0 &&
                        (water + dw > 25 || food + df > 100 ||
                         50 * held + 10 * (food + df) + 25 * (water + dw) > supply_room(gear)))
                        continue;
                    score(l, goal, loads, n, food, water, gear, money - cost, df, dw);
                } else {
                    for (int tent = 0; tent <= int(!cost); tent++) {
                        int cash = money - compass_price - tent_price * tent - cost;
                        int cap = min(cash, supply_room(tent));
                        int first = l.ns ? l.stops[0] : n;
                        int buy = step >= 0 && step < first ? dw : 0;
                        // Water thresholds are spaced two units apart (heat costs +2).
                        int low = max(first + 1 - buy, buy ? step + 1 : 1);
                        int high =
                            min({25, first * (tent ? 1 : 3) + 1, (cap - 10 * (n + 1 - df)) / 25});
                        for (int b = low; b <= high; b += (buy ? 1 : 2)) {
                            int maxf = min((cap - 25 * b) / 10, 2 * n + 1 - df);
                            if (maxf < 1 || maxf <= step)
                                continue;
                            score(l, goal, loads, n, maxf, b, tent, cash - b * 25 - maxf * 10, df,
                                  dw);
                            if (!cost)
                                for (int h = maxf - 3; h > n; h -= 3)
                                    score(l, goal, loads, n, h, b, tent, cash - b * 25 - h * 10, df,
                                          dw);
                        }
                    }
                }
            }
        }
    }
    // Deduplicate equivalent options using only their stop locations and
    // first action. A free refill adds no time, so keep supersets of stops.
    void choices(int goal, int loads) {
        int n = (goal >= d ? 2 * goal - d : d) + 2 * loads;
        vector<Leg> options;
        for (const Path &a : paths) {
            if ((goal <= 7) != (a[12] == 0) || a[d] != pos)
                continue;
            for (const Path &b : paths) {
                if ((goal <= 7) != (b[12] == 0) || a[goal] != b[goal])
                    continue;
                Leg l = {};
                l.target = goal > d ? a[d + 1] : (loads ? 48 : b[d - 1]);
                int i = 0;
                int shops[7], ns = 0;
                if (shopping && map[pos] == 2)
                    shops[ns++] = 0;
                auto add = [&](int j) {
                    ++i;
                    if (map[j] == 1)
                        l.stops[l.ns++] = i;
                    if (shopping && map[j] == 2)
                        shops[ns++] = i;
                };
                for (int j = d + 1; j <= goal; j++)
                    add(a[j]);
                i += 2 * loads;
                for (int j = goal - 1; j >= 1; j--)
                    add(b[j]);
                for (int j = -1; j < ns; j++) {
                    l.shop = j < 0 ? -1 : shops[j];
                    if (find(options.begin(), options.end(), l) == options.end())
                        options.push_back(l);
                }
            }
            if (d == goal)
                break;
        }
        for (auto &l : options) {
            bool skip = false;
            for (auto &r : options) {
                if (r.target == l.target && r.shop == l.shop && r.ns > l.ns &&
                    includes(r.stops, r.stops + r.ns, l.stops, l.stops + l.ns)) {
                    skip = true;
                    break;
                }
            }
            if (!skip)
                packs(l, goal, loads, n);
        }
    }
    void act(const int *s, const double *weights, unsigned seed) {
        pos = s[0];
        day = s[1];
        food = s[2];
        water = s[3];
        gear = s[4];
        money = s[5];
        held = s[6];
        t = s[7];
        reached = s[11];
        home = s[8];
        shopping = s[9];
        d = level(pos);
        copy(weights, weights + N, w);
        count = 0;
        best = other = Option{};
        best.q = other.q = -1e30;
        explore = seed != 0;
        if (explore)
            rng.seed(seed);
        if (home && pos != 48)
            choices(d, 0);
        else {
            if (pos != 48)
                choices(max(7, d), 0);
            for (int k = 0; k <= int(pos == 48 && held < 6); k++) {
                if (pos == 48 && k && !s[10])
                    break;
                choices(12, k);
            }
        }
    }
};
void output(const Option &a, double *out) {
    int fields[] = {a.target, a.food, a.water, a.tent, a.addF, a.addW, a.stop, a.loads, a.goal};
    copy(fields, fields + 9, out);
    out[9] = a.q;
    copy(a.x.begin(), a.x.end(), out + 10);
}
} // namespace
extern "C" {
void *new_agent() { return new Agent(); }
void release(void *p) { delete static_cast<Agent *>(p); }
void configure_equipment(void *p, int compass_price, int tent_price,
                         int compass_weight, int tent_weight) {
    Agent &a = *static_cast<Agent *>(p);
    a.compass_price = compass_price;
    a.tent_price = tent_price;
    a.compass_weight = compass_weight;
    a.tent_weight = tent_weight;
}
void prepare(void *p, const int *terrain, double hot, double storm, double rh, double rs,
             const int *matrix) {
    Agent &a = *static_cast<Agent *>(p);
    std::copy(terrain, terrain + 49, a.map);
    for (int i = 0; i < 3; i++) {
        a.hot.next[i] = .82 * matrix[3 * i + 1] / 20. + .18 * hot;
        a.storm.next[i] = .82 * matrix[3 * i + 2] / 20. + .18 * storm;
    }
    a.hot.init(hot, rh);
    a.storm.init(storm, rs);
}
int choose(void *p, const int *s, const double *w, unsigned seed, double *out) {
    Agent &a = *static_cast<Agent *>(p);
    a.act(s, w, seed);
    output(a.best, out);
    output(a.other, out + 18);
    if (seed)
        output(a.sample, out + 36);
    return a.count;
}
}
