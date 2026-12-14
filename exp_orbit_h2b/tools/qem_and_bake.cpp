// Starfire 04 H2B — Fast Manifold-Preserving QEM Decimator & Spatial-Grid PBR Baker
// Compile: g++ -O3 -std=c++17 qem_and_bake.cpp -o qem_and_bake
//
// Subcommands:
//   1. decimate <in_mesh.bin> <out_mesh.bin> <target_tris> <min_oct_flat_r>
//        Input binary format:
//          int32 nVerts, int32 nTris
//          float32[nVerts*3] pos
//          int32[nTris*3]    idx
//        Output binary format:
//          int32 nVerts, int32 nTris
//          float32[nVerts*3] pos
//          int32[nTris*3]    idx
//
//   2. bake <src_mesh.bin> <src_bc.rgb> <src_mr.rgb> <src_nrm.rgb> <src_tex_sz>
//           <dst_mesh.bin> <out_bc.rgb> <out_mr.rgb> <out_nrm.rgb> <dst_tex_sz>
//        src_mesh.bin: int32 nV, int32 nT, float32[nV*3] pos, float32[nV*3] nrm, float32[nV*2] uv, int32[nT*3] idx
//        dst_mesh.bin: int32 nV, int32 nT, float32[nV*3] pos, float32[nV*3] nrm, float32[nV*4] tan, float32[nV*2] uv, int32[nT*3] idx
//        Outputs raw uint8 RGB images of size dst_tex_sz x dst_tex_sz (with 8-px margin dilation).

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <queue>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

struct Vec3 {
    double x = 0, y = 0, z = 0;
    Vec3() = default;
    Vec3(double a, double b, double c) : x(a), y(b), z(c) {}
    Vec3 operator+(const Vec3& o) const { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3& o) const { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator*(double s) const { return {x * s, y * s, z * s}; }
};

static inline double dot3(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline Vec3 cross3(const Vec3& a, const Vec3& b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
static inline double norm3(const Vec3& a) { return std::sqrt(dot3(a, a)); }
static inline Vec3 normalize3(const Vec3& a) {
    double l = norm3(a);
    return l > 1e-12 ? Vec3{a.x / l, a.y / l, a.z / l} : Vec3{0, 0, 1};
}

// Symmetric 4x4 Quadric (10 unique entries)
struct Quadric {
    double q[10] = {0};
    void addPlane(double a, double b, double c, double d, double w = 1.0) {
        q[0] += w * a * a; q[1] += w * a * b; q[2] += w * a * c; q[3] += w * a * d;
        q[4] += w * b * b; q[5] += w * b * c; q[6] += w * b * d;
        q[7] += w * c * c; q[8] += w * c * d;
        q[9] += w * d * d;
    }
    Quadric operator+(const Quadric& o) const {
        Quadric r;
        for (int i = 0; i < 10; ++i) r.q[i] = q[i] + o.q[i];
        return r;
    }
    double eval(const Vec3& v) const {
        double x = v.x, y = v.y, z = v.z;
        double r = q[0]*x*x + 2*q[1]*x*y + 2*q[2]*x*z + 2*q[3]*x
                 + q[4]*y*y + 2*q[5]*y*z + 2*q[6]*y
                 + q[7]*z*z + 2*q[8]*z + q[9];
        return r < 0.0 ? 0.0 : r;
    }
    bool solveOptimal(Vec3& out) const {
        // Solve 3x3 symmetric linear system A * p = -b
        double a00 = q[0], a01 = q[1], a02 = q[2];
        double a11 = q[4], a12 = q[5], a22 = q[7];
        double det = a00 * (a11 * a22 - a12 * a12)
                   - a01 * (a01 * a22 - a12 * a02)
                   + a02 * (a01 * a12 - a11 * a02);
        if (std::fabs(det) < 1e-10) return false;
        double inv = 1.0 / det;
        double c00 = (a11 * a22 - a12 * a12) * inv;
        double c01 = (a02 * a12 - a01 * a22) * inv;
        double c02 = (a01 * a12 - a02 * a11) * inv;
        double c11 = (a00 * a22 - a02 * a02) * inv;
        double c12 = (a01 * a02 - a00 * a12) * inv;
        double c22 = (a00 * a11 - a01 * a01) * inv;
        double b0 = -q[3], b1 = -q[6], b2 = -q[8];
        out.x = c00 * b0 + c01 * b1 + c02 * b2;
        out.y = c01 * b0 + c11 * b1 + c12 * b2;
        out.z = c02 * b0 + c12 * b1 + c22 * b2;
        return std::isfinite(out.x) && std::isfinite(out.y) && std::isfinite(out.z);
    }
};

static double octFlatDist(double x, double y) {
    static const double c45 = 0.7071067811865475;
    double ax = std::fabs(x), ay = std::fabs(y);
    return std::max(std::max(ax, ay), (ax + ay) * c45);
}

// Exact 2D min distance from (0,0) to triangle ABC
static double triMinAxisDist2D(const Vec3& a, const Vec3& b, const Vec3& c) {
    auto cross2 = [](double ux, double uy, double vx, double vy, double wx, double wy) {
        return (vx - ux) * (wy - uy) - (vy - uy) * (wx - ux);
    };
    double c1 = cross2(a.x, a.y, b.x, b.y, 0.0, 0.0);
    double c2 = cross2(b.x, b.y, c.x, c.y, 0.0, 0.0);
    double c3 = cross2(c.x, c.y, a.x, a.y, 0.0, 0.0);
    double area2 = cross2(a.x, a.y, b.x, b.y, c.x, c.y);
    bool neg = (c1 < -1e-9) || (c2 < -1e-9) || (c3 < -1e-9);
    bool pos = (c1 > 1e-9) || (c2 > 1e-9) || (c3 > 1e-9);
    if (!(neg && pos) && std::fabs(area2) > 1e-9) return 0.0;
    auto segD2 = [](double ux, double uy, double vx, double vy) {
        double dx = vx - ux, dy = vy - uy;
        double l2 = dx * dx + dy * dy;
        double t = (l2 < 1e-12) ? 0.0 : std::clamp((-ux * dx - uy * dy) / l2, 0.0, 1.0);
        double qx = ux + t * dx, qy = uy + t * dy;
        return qx * qx + qy * qy;
    };
    double d2 = std::min(segD2(a.x, a.y, b.x, b.y), std::min(segD2(b.x, b.y, c.x, c.y), segD2(c.x, c.y, a.x, a.y)));
    return std::sqrt(std::max(0.0, d2));
}

static inline uint64_t edgeKey(int u, int v) {
    if (u > v) std::swap(u, v);
    return (uint64_t(uint32_t(u)) << 32) | uint32_t(v);
}

struct EdgeCand {
    double cost;
    int u, v;
    int verU, verV;
    Vec3 opt;
    bool operator>(const EdgeCand& o) const { return cost > o.cost; }
};

static int runDecimate(const std::string& inPath, const std::string& outPath, int targetTris, double minOctR) {
    std::ifstream fin(inPath, std::ios::binary);
    if (!fin) { std::cerr << "Cannot open " << inPath << "\n"; return 1; }
    int32_t nV = 0, nT = 0;
    fin.read((char*)&nV, 4);
    fin.read((char*)&nT, 4);
    std::vector<float> posF(nV * 3);
    std::vector<int32_t> idxI(nT * 3);
    fin.read((char*)posF.data(), nV * 3 * 4);
    fin.read((char*)idxI.data(), nT * 3 * 4);
    fin.close();

    std::vector<Vec3> verts(nV);
    for (int i = 0; i < nV; ++i) verts[i] = {posF[3*i], posF[3*i+1], posF[3*i+2]};

    struct Tri { int v[3]; bool alive; Vec3 n; };
    std::vector<Tri> tris(nT);
    std::vector<std::vector<int>> vTris(nV);
    std::vector<bool> vAlive(nV, true);
    std::vector<int> vVer(nV, 0);
    std::vector<bool> vBoundary(nV, false);
    std::vector<Quadric> vQ(nV);

    std::unordered_map<uint64_t, int> edgeCounts;
    edgeCounts.reserve(nT * 2);

    int liveTris = 0;
    for (int i = 0; i < nT; ++i) {
        int a = idxI[3*i], b = idxI[3*i+1], c = idxI[3*i+2];
        if (a == b || b == c || c == a) { tris[i] = {{a,b,c}, false, {}}; continue; }
        Vec3 cr = cross3(verts[b] - verts[a], verts[c] - verts[a]);
        double l = norm3(cr);
        if (l < 1e-12) { tris[i] = {{a,b,c}, false, {}}; continue; }
        Vec3 n = cr * (1.0 / l);
        double d = -dot3(n, verts[a]);
        double area = 0.5 * l;
        tris[i] = {{a, b, c}, true, n};
        vTris[a].push_back(i);
        vTris[b].push_back(i);
        vTris[c].push_back(i);
        vQ[a].addPlane(n.x, n.y, n.z, d, area);
        vQ[b].addPlane(n.x, n.y, n.z, d, area);
        vQ[c].addPlane(n.x, n.y, n.z, d, area);
        edgeCounts[edgeKey(a, b)]++;
        edgeCounts[edgeKey(b, c)]++;
        edgeCounts[edgeKey(c, a)]++;
        liveTris++;
    }

    // Penalize boundary edges so open boundaries stay locked
    for (const auto& kv : edgeCounts) {
        if (kv.second == 1) {
            int u = int(kv.first >> 32), v = int(kv.first & 0xFFFFFFFFu);
            vBoundary[u] = true;
            vBoundary[v] = true;
        }
    }

    auto computeCandidate = [&](int u, int v, EdgeCand& out) -> bool {
        if (u == v || !vAlive[u] || !vAlive[v]) return false;
        if (vBoundary[u] || vBoundary[v]) return false; // lock open boundary verts
        Quadric qsum = vQ[u] + vQ[v];
        Vec3 mid = (verts[u] + verts[v]) * 0.5;
        Vec3 best = mid;
        double bestCost = qsum.eval(mid);
        double cu = qsum.eval(verts[u]);
        if (cu < bestCost) { bestCost = cu; best = verts[u]; }
        double cv = qsum.eval(verts[v]);
        if (cv < bestCost) { bestCost = cv; best = verts[v]; }
        double eLen = norm3(verts[u] - verts[v]);
        Vec3 opt;
        if (qsum.solveOptimal(opt)) {
            if (norm3(opt - mid) <= std::max(1.5 * eLen, 0.25)) {
                double co = qsum.eval(opt);
                if (co < bestCost) { bestCost = co; best = opt; }
            }
        }
        // Mild edge-length regularization collapses dense asymmetric Hunyuan clusters first -> balanced octant density!
        bestCost += 2.0e-4 * eLen * eLen;
        // Keep Z bounds within [0, 32] and protect min inner octagonal flat radius
        best.z = std::clamp(best.z, 0.0, 32.0);
        if (octFlatDist(best.x, best.y) < minOctR) {
            double cur = octFlatDist(best.x, best.y);
            if (cur > 1e-6) {
                double sc = minOctR / cur;
                best.x *= sc;
                best.y *= sc;
            }
            bestCost = qsum.eval(best) + 2.0e-4 * eLen * eLen + 0.005;
        }
        out = {bestCost, u, v, vVer[u], vVer[v], best};
        return true;
    };

    std::priority_queue<EdgeCand, std::vector<EdgeCand>, std::greater<EdgeCand>> pq;
    for (const auto& kv : edgeCounts) {
        if (kv.second == 2) {
            int u = int(kv.first >> 32), v = int(kv.first & 0xFFFFFFFFu);
            EdgeCand ec;
            if (computeCandidate(u, v, ec)) pq.push(ec);
        }
    }

    std::vector<int> nbU, nbV;
    int collapsed = 0;
    while (liveTris > targetTris && !pq.empty()) {
        EdgeCand cand = pq.top();
        pq.pop();
        int u = cand.u, v = cand.v;
        if (!vAlive[u] || !vAlive[v] || vVer[u] != cand.verU || vVer[v] != cand.verV) continue;

        // Collect neighbors of u and v via incident live tris -> strict manifold link condition!
        nbU.clear(); nbV.clear();
        int sharedTris = 0;
        for (int ti : vTris[u]) {
            if (!tris[ti].alive) continue;
            bool hasV = false;
            for (int k = 0; k < 3; ++k) {
                int w = tris[ti].v[k];
                if (w == v) hasV = true;
                else if (w != u) nbU.push_back(w);
            }
            if (hasV) sharedTris++;
        }
        if (sharedTris != 2) continue; // Only collapse strict interior manifold edges!
        for (int ti : vTris[v]) {
            if (!tris[ti].alive) continue;
            for (int k = 0; k < 3; ++k) {
                int w = tris[ti].v[k];
                if (w != v && w != u) nbV.push_back(w);
            }
        }
        std::sort(nbU.begin(), nbU.end());
        nbU.erase(std::unique(nbU.begin(), nbU.end()), nbU.end());
        std::sort(nbV.begin(), nbV.end());
        nbV.erase(std::unique(nbV.begin(), nbV.end()), nbV.end());

        // Count common neighbors |N(u) ∩ N(v)| — MUST equal 2 to guarantee 0 non-manifold edges!
        int common = 0;
        size_t iu = 0, iv = 0;
        while (iu < nbU.size() && iv < nbV.size()) {
            if (nbU[iu] == nbV[iv]) { common++; iu++; iv++; }
            else if (nbU[iu] < nbV[iv]) iu++;
            else iv++;
        }
        if (common != 2) continue;

        // Reject severe normal flips, degenerate slivers, or face-to-axis keepout violations!
        bool bad = false;
        auto checkRing = [&](int vertIdx) {
            for (int ti : vTris[vertIdx]) {
                if (!tris[ti].alive) continue;
                int a = tris[ti].v[0], b = tris[ti].v[1], c = tris[ti].v[2];
                if ((a == u || b == u || c == u) && (a == v || b == v || c == v)) continue;
                Vec3 pa = (a == u || a == v) ? cand.opt : verts[a];
                Vec3 pb = (b == u || b == v) ? cand.opt : verts[b];
                Vec3 pc = (c == u || c == v) ? cand.opt : verts[c];
                Vec3 cr = cross3(pb - pa, pc - pa);
                double l = norm3(cr);
                if (l < 1e-4) { bad = true; return; }
                Vec3 nn = cr * (1.0 / l);
                double minDot = (l < 0.08) ? -0.25 : 0.05;
                if (dot3(nn, tris[ti].n) < minDot) { bad = true; return; }
                if (triMinAxisDist2D(pa, pb, pc) < minOctR - 0.05) { bad = true; return; }
            }
        };
        checkRing(u);
        if (!bad) checkRing(v);
        if (bad) continue;

        // Execute collapse: merge v into u at cand.opt
        verts[u] = cand.opt;
        vQ[u] = vQ[u] + vQ[v];
        vAlive[v] = false;
        vVer[u]++;
        collapsed++;

        // Update incident triangles
        std::vector<int> mergedTris;
        mergedTris.reserve(vTris[u].size() + vTris[v].size());
        for (int ti : vTris[u]) {
            if (!tris[ti].alive) continue;
            bool hasV = (tris[ti].v[0] == v || tris[ti].v[1] == v || tris[ti].v[2] == v);
            if (hasV) {
                tris[ti].alive = false;
                liveTris--;
            } else {
                Vec3 cr = cross3(verts[tris[ti].v[1]] - verts[tris[ti].v[0]], verts[tris[ti].v[2]] - verts[tris[ti].v[0]]);
                tris[ti].n = normalize3(cr);
                mergedTris.push_back(ti);
            }
        }
        for (int ti : vTris[v]) {
            if (!tris[ti].alive) continue;
            for (int k = 0; k < 3; ++k) if (tris[ti].v[k] == v) tris[ti].v[k] = u;
            if (tris[ti].v[0] == tris[ti].v[1] || tris[ti].v[1] == tris[ti].v[2] || tris[ti].v[2] == tris[ti].v[0]) {
                tris[ti].alive = false;
                liveTris--;
            } else {
                Vec3 cr = cross3(verts[tris[ti].v[1]] - verts[tris[ti].v[0]], verts[tris[ti].v[2]] - verts[tris[ti].v[0]]);
                tris[ti].n = normalize3(cr);
                mergedTris.push_back(ti);
            }
        }
        vTris[u] = std::move(mergedTris);
        vTris[v].clear();

        // Push updated edge candidates around u
        std::vector<int> newNbs;
        for (int ti : vTris[u]) {
            for (int k = 0; k < 3; ++k) {
                int w = tris[ti].v[k];
                if (w != u && vAlive[w]) newNbs.push_back(w);
            }
        }
        std::sort(newNbs.begin(), newNbs.end());
        newNbs.erase(std::unique(newNbs.begin(), newNbs.end()), newNbs.end());
        for (int w : newNbs) {
            EdgeCand ec;
            if (computeCandidate(u, w, ec)) pq.push(ec);
        }
    }

    // Compact output mesh
    std::vector<int32_t> remap(nV, -1);
    std::vector<float> outPos;
    std::vector<int32_t> outIdx;
    outIdx.reserve(liveTris * 3);
    for (int i = 0; i < nT; ++i) {
        if (!tris[i].alive) continue;
        for (int k = 0; k < 3; ++k) {
            int ov = tris[i].v[k];
            if (remap[ov] < 0) {
                remap[ov] = int32_t(outPos.size() / 3);
                outPos.push_back(float(verts[ov].x));
                outPos.push_back(float(verts[ov].y));
                outPos.push_back(float(verts[ov].z));
            }
            outIdx.push_back(remap[ov]);
        }
    }
    int32_t outNV = int32_t(outPos.size() / 3);
    int32_t outNT = int32_t(outIdx.size() / 3);
    std::ofstream fout(outPath, std::ios::binary);
    fout.write((char*)&outNV, 4);
    fout.write((char*)&outNT, 4);
    fout.write((char*)outPos.data(), outPos.size() * 4);
    fout.write((char*)outIdx.data(), outIdx.size() * 4);
    fout.close();
    std::cout << "QEM Decimate DONE: " << nT << " -> " << outNT << " tris (" << outNV << " verts, " << collapsed << " collapses)\n";
    return 0;
}

// =========================================================================
// Exact Point-to-Triangle Closest Point + Barycentric Coords (Ericson RTCD)
// =========================================================================
static void closestPtOnTri(const Vec3& p, const Vec3& a, const Vec3& b, const Vec3& c, double& uOut, double& vOut, double& wOut, Vec3& qOut) {
    Vec3 ab = b - a, ac = c - a, ap = p - a;
    double d1 = dot3(ab, ap), d2 = dot3(ac, ap);
    if (d1 <= 0.0 && d2 <= 0.0) { uOut = 1; vOut = 0; wOut = 0; qOut = a; return; }
    Vec3 bp = p - b;
    double d3 = dot3(ab, bp), d4 = dot3(ac, bp);
    if (d3 >= 0.0 && d4 <= d3) { uOut = 0; vOut = 1; wOut = 0; qOut = b; return; }
    double vc = d1 * d4 - d3 * d2;
    if (vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0) {
        double v = d1 / (d1 - d3);
        uOut = 1 - v; vOut = v; wOut = 0; qOut = a + ab * v; return;
    }
    Vec3 cp = p - c;
    double d5 = dot3(ab, cp), d6 = dot3(ac, cp);
    if (d6 >= 0.0 && d5 <= d6) { uOut = 0; vOut = 0; wOut = 1; qOut = c; return; }
    double vb = d5 * d2 - d1 * d6;
    if (vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0) {
        double w = d2 / (d2 - d6);
        uOut = 1 - w; vOut = 0; wOut = w; qOut = a + ac * w; return;
    }
    double va = d3 * d6 - d5 * d4;
    if (va <= 0.0 && (d4 - d3) >= 0.0 && (d5 - d6) >= 0.0) {
        double w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        uOut = 0; vOut = 1 - w; wOut = w; qOut = b + (c - b) * w; return;
    }
    double denom = 1.0 / (va + vb + vc);
    double v = vb * denom, w = vc * denom;
    uOut = 1.0 - v - w; vOut = v; wOut = w;
    qOut = a + ab * v + ac * w;
}

static void sampleRGBBilinear(const std::vector<uint8_t>& img, int sz, double u, double v, double out[3]) {
    u = u - std::floor(u);
    v = v - std::floor(v);
    double fx = u * (sz - 1), fy = v * (sz - 1);
    int x0 = std::clamp(int(std::floor(fx)), 0, sz - 1);
    int y0 = std::clamp(int(std::floor(fy)), 0, sz - 1);
    int x1 = std::min(x0 + 1, sz - 1);
    int y1 = std::min(y0 + 1, sz - 1);
    double tx = fx - x0, ty = fy - y0;
    const uint8_t* p00 = &img[(y0 * sz + x0) * 3];
    const uint8_t* p10 = &img[(y0 * sz + x1) * 3];
    const uint8_t* p01 = &img[(y1 * sz + x0) * 3];
    const uint8_t* p11 = &img[(y1 * sz + x1) * 3];
    for (int c = 0; c < 3; ++c) {
        double top = p00[c] * (1 - tx) + p10[c] * tx;
        double bot = p01[c] * (1 - tx) + p11[c] * tx;
        out[c] = top * (1 - ty) + bot * ty;
    }
}

static int runBake(
    const std::string& srcMeshPath, const std::string& srcBcPath, const std::string& srcMrPath, const std::string& srcNrmPath, int srcSz,
    const std::string& dstMeshPath, const std::string& outBcPath, const std::string& outMrPath, const std::string& outNrmPath, int dstSz,
    bool cageRaycast = false
) {
    // Load src mesh
    std::ifstream fs(srcMeshPath, std::ios::binary);
    int32_t sNV = 0, sNT = 0;
    fs.read((char*)&sNV, 4); fs.read((char*)&sNT, 4);
    std::vector<float> sPosF(sNV*3), sNrmF(sNV*3), sUvF(sNV*2);
    std::vector<int32_t> sIdx(sNT*3);
    fs.read((char*)sPosF.data(), sNV*3*4);
    fs.read((char*)sNrmF.data(), sNV*3*4);
    fs.read((char*)sUvF.data(), sNV*2*4);
    fs.read((char*)sIdx.data(), sNT*3*4);
    fs.close();

    auto loadRawRGB = [&](const std::string& p) {
        std::vector<uint8_t> buf(size_t(srcSz) * srcSz * 3);
        std::ifstream f(p, std::ios::binary);
        f.read((char*)buf.data(), buf.size());
        return buf;
    };
    auto srcBc = loadRawRGB(srcBcPath);
    auto srcMr = loadRawRGB(srcMrPath);
    auto srcNrm = loadRawRGB(srcNrmPath);

    // Load dst mesh
    std::ifstream fd(dstMeshPath, std::ios::binary);
    int32_t dNV = 0, dNT = 0;
    fd.read((char*)&dNV, 4); fd.read((char*)&dNT, 4);
    std::vector<float> dPosF(dNV*3), dNrmF(dNV*3), dTanF(dNV*4), dUvF(dNV*2);
    std::vector<int32_t> dIdx(dNT*3);
    fd.read((char*)dPosF.data(), dNV*3*4);
    fd.read((char*)dNrmF.data(), dNV*3*4);
    fd.read((char*)dTanF.data(), dNV*4*4);
    fd.read((char*)dUvF.data(), dNV*2*4);
    fd.read((char*)dIdx.data(), dNT*3*4);
    fd.close();

    // Build spatial hash grid (cell size = 1.0 m) over src triangles
    Vec3 bmin{1e9, 1e9, 1e9}, bmax{-1e9, -1e9, -1e9};
    std::vector<Vec3> sPos(sNV), sNrm(sNV);
    for (int i = 0; i < sNV; ++i) {
        sPos[i] = {sPosF[3*i], sPosF[3*i+1], sPosF[3*i+2]};
        sNrm[i] = normalize3({sNrmF[3*i], sNrmF[3*i+1], sNrmF[3*i+2]});
        bmin.x = std::min(bmin.x, sPos[i].x); bmax.x = std::max(bmax.x, sPos[i].x);
        bmin.y = std::min(bmin.y, sPos[i].y); bmax.y = std::max(bmax.y, sPos[i].y);
        bmin.z = std::min(bmin.z, sPos[i].z); bmax.z = std::max(bmax.z, sPos[i].z);
    }
    const double cellSz = 1.0;
    int gx = std::max(1, int(std::ceil((bmax.x - bmin.x) / cellSz)) + 1);
    int gy = std::max(1, int(std::ceil((bmax.y - bmin.y) / cellSz)) + 1);
    int gz = std::max(1, int(std::ceil((bmax.z - bmin.z) / cellSz)) + 1);
    std::vector<std::vector<int32_t>> grid(size_t(gx) * gy * gz);
    std::vector<Vec3> sFaceN(sNT);
    auto cellIdx = [&](int ix, int iy, int iz) -> size_t { return (size_t(ix) * gy + iy) * gz + iz; };

    // Optional polar (angle x Z) and XY acceleration grids for enclosing cage raycasting
    const int nABin = 64, nZBin = 32, nXYBin = 48;
    std::vector<std::vector<int32_t>> polarBins;
    std::vector<std::vector<int32_t>> xyBins;
    if (cageRaycast) {
        polarBins.resize(nABin * nZBin);
        xyBins.resize(nXYBin * nXYBin);
    }
    auto angToBin = [&](double x, double y) {
        double a = std::atan2(y, x);
        if (a < 0.0) a += 2.0 * M_PI;
        return std::clamp(int(a / (2.0 * M_PI) * nABin), 0, nABin - 1);
    };

    for (int ti = 0; ti < sNT; ++ti) {
        const Vec3& a = sPos[sIdx[3*ti]];
        const Vec3& b = sPos[sIdx[3*ti+1]];
        const Vec3& c = sPos[sIdx[3*ti+2]];
        sFaceN[ti] = normalize3(cross3(b - a, c - a));
        int x0 = std::clamp(int((std::min({a.x, b.x, c.x}) - bmin.x) / cellSz), 0, gx - 1);
        int x1 = std::clamp(int((std::max({a.x, b.x, c.x}) - bmin.x) / cellSz), 0, gx - 1);
        int y0 = std::clamp(int((std::min({a.y, b.y, c.y}) - bmin.y) / cellSz), 0, gy - 1);
        int y1 = std::clamp(int((std::max({a.y, b.y, c.y}) - bmin.y) / cellSz), 0, gy - 1);
        int z0 = std::clamp(int((std::min({a.z, b.z, c.z}) - bmin.z) / cellSz), 0, gz - 1);
        int z1 = std::clamp(int((std::max({a.z, b.z, c.z}) - bmin.z) / cellSz), 0, gz - 1);
        for (int ix = x0; ix <= x1; ++ix)
            for (int iy = y0; iy <= y1; ++iy)
                for (int iz = z0; iz <= z1; ++iz)
                    grid[cellIdx(ix, iy, iz)].push_back(ti);
        if (cageRaycast) {
            int bz0 = std::clamp(int(std::floor(std::min({a.z, b.z, c.z}))), 0, nZBin - 1);
            int bz1 = std::clamp(int(std::floor(std::max({a.z, b.z, c.z}))), 0, nZBin - 1);
            int ba0 = angToBin(a.x, a.y), ba1 = angToBin(b.x, b.y), ba2 = angToBin(c.x, c.y);
            int bminA = std::min({ba0, ba1, ba2}), bmaxA = std::max({ba0, ba1, ba2});
            if (bmaxA - bminA > nABin / 2) {
                for (int bz = bz0; bz <= bz1; ++bz) {
                    for (int ba = 0; ba <= bminA + 1 && ba < nABin; ++ba) polarBins[ba * nZBin + bz].push_back(ti);
                    for (int ba = std::max(0, bmaxA - 1); ba < nABin; ++ba) polarBins[ba * nZBin + bz].push_back(ti);
                }
            } else {
                int lo = std::max(0, bminA - 1), hi = std::min(nABin - 1, bmaxA + 1);
                for (int bz = bz0; bz <= bz1; ++bz)
                    for (int ba = lo; ba <= hi; ++ba)
                        polarBins[ba * nZBin + bz].push_back(ti);
            }
            int qx0 = std::clamp(int((std::min({a.x, b.x, c.x}) + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
            int qx1 = std::clamp(int((std::max({a.x, b.x, c.x}) + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
            int qy0 = std::clamp(int((std::min({a.y, b.y, c.y}) + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
            int qy1 = std::clamp(int((std::max({a.y, b.y, c.y}) + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
            for (int qx = qx0; qx <= qx1; ++qx)
                for (int qy = qy0; qy <= qy1; ++qy)
                    xyBins[qx * nXYBin + qy].push_back(ti);
        }
    }

    auto rayHitCandidates = [&](const Vec3& O, const Vec3& D, double tMax, const std::vector<int32_t>& cands, int& outTi, double& outBu, double& outBv, double& outBw) -> bool {
        double bestT = tMax;
        outTi = -1;
        for (int sti : cands) {
            const Vec3& a = sPos[sIdx[3*sti]];
            const Vec3& b = sPos[sIdx[3*sti+1]];
            const Vec3& c = sPos[sIdx[3*sti+2]];
            Vec3 e1 = b - a, e2 = c - a;
            Vec3 pvec = cross3(D, e2);
            double det = dot3(e1, pvec);
            if (std::fabs(det) < 1e-10) continue;
            double invDet = 1.0 / det;
            Vec3 tvec = O - a;
            double u = dot3(tvec, pvec) * invDet;
            if (u < -1e-5 || u > 1.0 + 1e-5) continue;
            Vec3 qvec = cross3(tvec, e1);
            double v = dot3(D, qvec) * invDet;
            if (v < -1e-5 || u + v > 1.0 + 1e-5) continue;
            double t = dot3(e2, qvec) * invDet;
            if (t > 0.0 && t < bestT) {
                bestT = t;
                outTi = sti;
                outBu = std::max(0.0, 1.0 - u - v);
                outBv = std::max(0.0, u);
                outBw = std::max(0.0, v);
            }
        }
        return outTi >= 0;
    };

    std::vector<uint8_t> outBc(size_t(dstSz) * dstSz * 3, 180);
    std::vector<uint8_t> outMr(size_t(dstSz) * dstSz * 3, 160);
    std::vector<uint8_t> outNrm(size_t(dstSz) * dstSz * 3, 128);
    for (size_t i = 0; i < size_t(dstSz) * dstSz; ++i) { outNrm[3*i+2] = 255; outMr[3*i] = 255; outMr[3*i+1] = 178; outMr[3*i+2] = 15; }
    std::vector<uint8_t> mask(size_t(dstSz) * dstSz, 0);

    // Rasterize dst triangles in UV0 space
    for (int ti = 0; ti < dNT; ++ti) {
        int i0 = dIdx[3*ti], i1 = dIdx[3*ti+1], i2 = dIdx[3*ti+2];
        double u0 = dUvF[2*i0] * dstSz, v0 = dUvF[2*i0+1] * dstSz;
        double u1 = dUvF[2*i1] * dstSz, v1 = dUvF[2*i1+1] * dstSz;
        double u2 = dUvF[2*i2] * dstSz, v2 = dUvF[2*i2+1] * dstSz;
        int minX = std::clamp(int(std::floor(std::min({u0, u1, u2}))), 0, dstSz - 1);
        int maxX = std::clamp(int(std::ceil(std::max({u0, u1, u2}))), 0, dstSz - 1);
        int minY = std::clamp(int(std::floor(std::min({v0, v1, v2}))), 0, dstSz - 1);
        int maxY = std::clamp(int(std::ceil(std::max({v0, v1, v2}))), 0, dstSz - 1);

        double denom = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2);
        if (std::fabs(denom) < 1e-9) continue;
        double invD = 1.0 / denom;

        Vec3 P0{dPosF[3*i0], dPosF[3*i0+1], dPosF[3*i0+2]};
        Vec3 P1{dPosF[3*i1], dPosF[3*i1+1], dPosF[3*i1+2]};
        Vec3 P2{dPosF[3*i2], dPosF[3*i2+1], dPosF[3*i2+2]};
        Vec3 N0{dNrmF[3*i0], dNrmF[3*i0+1], dNrmF[3*i0+2]};
        Vec3 N1{dNrmF[3*i1], dNrmF[3*i1+1], dNrmF[3*i1+2]};
        Vec3 N2{dNrmF[3*i2], dNrmF[3*i2+1], dNrmF[3*i2+2]};
        Vec3 T0{dTanF[4*i0], dTanF[4*i0+1], dTanF[4*i0+2]};
        Vec3 T1{dTanF[4*i1], dTanF[4*i1+1], dTanF[4*i1+2]};
        Vec3 T2{dTanF[4*i2], dTanF[4*i2+1], dTanF[4*i2+2]};
        double tSign = dTanF[4*i0+3] >= 0 ? 1.0 : -1.0;

        for (int py = minY; py <= maxY; ++py) {
            double y = py + 0.5;
            for (int px = minX; px <= maxX; ++px) {
                double x = px + 0.5;
                double w0 = ((v1 - v2) * (x - u2) + (u2 - u1) * (y - v2)) * invD;
                double w1 = ((v2 - v0) * (x - u2) + (u0 - u2) * (y - v2)) * invD;
                double w2 = 1.0 - w0 - w1;
                if (w0 < -0.002 || w1 < -0.002 || w2 < -0.002) continue;

                Vec3 p3 = P0 * w0 + P1 * w1 + P2 * w2;
                Vec3 dn = normalize3(N0 * w0 + N1 * w1 + N2 * w2);
                Vec3 dt = normalize3(T0 * w0 + T1 * w1 + T2 * w2);
                dt = normalize3(dt - dn * dot3(dn, dt));
                Vec3 db = cross3(dn, dt) * tSign;

                int bestTi = -1;
                double bestBu = 1, bestBv = 0, bestBw = 0;

                if (cageRaycast) {
                    double rxy = std::hypot(p3.x, p3.y);
                    Vec3 radOut = (rxy > 1e-6) ? Vec3{p3.x / rxy, p3.y / rxy, 0.0} : Vec3{1.0, 0.0, 0.0};
                    double rDot = dot3(dn, radOut);
                    double zClamped = std::clamp(p3.z, 0.12, 31.88);
                    int ba = angToBin(p3.x, p3.y);
                    int bz = std::clamp(int(std::floor(zClamped)), 0, nZBin - 1);
                    if (rDot > 0.30) {
                        // Exterior surface: cast inward radial ray from enclosing outer cage (r=30m -> 15m)
                        Vec3 O{30.0 * radOut.x, 30.0 * radOut.y, zClamped};
                        Vec3 D{-radOut.x, -radOut.y, 0.0};
                        rayHitCandidates(O, D, 15.0, polarBins[ba * nZBin + bz], bestTi, bestBu, bestBv, bestBw);
                    } else if (rDot < -0.30) {
                        // Inner bore wall: cast outward radial ray from bore interior (r=13m -> 26m)
                        Vec3 O{13.0 * radOut.x, 13.0 * radOut.y, zClamped};
                        Vec3 D{radOut.x, radOut.y, 0.0};
                        rayHitCandidates(O, D, 13.0, polarBins[ba * nZBin + bz], bestTi, bestBu, bestBv, bestBw);
                    } else if (dn.z > 0.50 && p3.z > 18.0) {
                        // Front annular lip/bezel: cast axial -Z ray from front cage
                        int qx = std::clamp(int((p3.x + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
                        int qy = std::clamp(int((p3.y + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
                        rayHitCandidates(Vec3{p3.x, p3.y, 34.0}, Vec3{0, 0, -1}, 14.0, xyBins[qx * nXYBin + qy], bestTi, bestBu, bestBv, bestBw);
                    } else if (dn.z < -0.50 && p3.z < 14.0) {
                        // Rear annular lip: cast axial +Z ray from rear cage
                        int qx = std::clamp(int((p3.x + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
                        int qy = std::clamp(int((p3.y + 26.0) / 52.0 * nXYBin), 0, nXYBin - 1);
                        rayHitCandidates(Vec3{p3.x, p3.y, -2.0}, Vec3{0, 0, 1}, 14.0, xyBins[qx * nXYBin + qy], bestTi, bestBu, bestBv, bestBw);
                    }
                    // Grazing step/groove faces still on the exterior: fall back to outer radial cage before closest-point!
                    if (bestTi < 0 && rxy > 18.5) {
                        Vec3 O{30.0 * radOut.x, 30.0 * radOut.y, zClamped};
                        Vec3 D{-radOut.x, -radOut.y, 0.0};
                        rayHitCandidates(O, D, 15.0, polarBins[ba * nZBin + bz], bestTi, bestBu, bestBv, bestBw);
                    }
                }

                if (bestTi < 0) {
                    // Expanding shell search in spatial grid for nearest normal-compatible src triangle
                    int cx = std::clamp(int((p3.x - bmin.x) / cellSz), 0, gx - 1);
                    int cy = std::clamp(int((p3.y - bmin.y) / cellSz), 0, gy - 1);
                    int cz = std::clamp(int((p3.z - bmin.z) / cellSz), 0, gz - 1);

                    double bestD2 = 1e18;
                    double anyD2 = 1e18;
                    int anyTi = -1;
                    double anyBu = 1, anyBv = 0, anyBw = 0;

                    for (int rad = 0; rad <= 3; ++rad) {
                        int x0 = std::max(0, cx - rad), x1 = std::min(gx - 1, cx + rad);
                        int y0 = std::max(0, cy - rad), y1 = std::min(gy - 1, cy + rad);
                        int z0 = std::max(0, cz - rad), z1 = std::min(gz - 1, cz + rad);
                        for (int ix = x0; ix <= x1; ++ix) {
                            for (int iy = y0; iy <= y1; ++iy) {
                                for (int iz = z0; iz <= z1; ++iz) {
                                    if (rad > 0 && ix > x0 && ix < x1 && iy > y0 && iy < y1 && iz > z0 && iz < z1) continue;
                                    const auto& cell = grid[cellIdx(ix, iy, iz)];
                                    for (int sti : cell) {
                                        double nd = dot3(dn, sFaceN[sti]);
                                        const Vec3& sa = sPos[sIdx[3*sti]];
                                        const Vec3& sb = sPos[sIdx[3*sti+1]];
                                        const Vec3& sc = sPos[sIdx[3*sti+2]];
                                        double bu, bv, bw; Vec3 q;
                                        closestPtOnTri(p3, sa, sb, sc, bu, bv, bw, q);
                                        Vec3 diff = p3 - q;
                                        double d2 = dot3(diff, diff);
                                        if (d2 < anyD2) { anyD2 = d2; anyTi = sti; anyBu = bu; anyBv = bv; anyBw = bw; }
                                        if (nd > 0.15 && d2 < bestD2) { bestD2 = d2; bestTi = sti; bestBu = bu; bestBv = bv; bestBw = bw; }
                                    }
                                }
                            }
                        }
                        if (bestTi >= 0 && bestD2 <= (rad * cellSz) * (rad * cellSz) + 0.25) break;
                    }
                    if (bestTi < 0) { bestTi = anyTi; bestBu = anyBu; bestBv = anyBv; bestBw = anyBw; }
                }
                if (bestTi < 0) continue;

                int j0 = sIdx[3*bestTi], j1 = sIdx[3*bestTi+1], j2 = sIdx[3*bestTi+2];
                double su = sUvF[2*j0] * bestBu + sUvF[2*j1] * bestBv + sUvF[2*j2] * bestBw;
                double sv = sUvF[2*j0+1] * bestBu + sUvF[2*j1+1] * bestBv + sUvF[2*j2+1] * bestBw;

                double bc[3], mr[3], nm[3];
                sampleRGBBilinear(srcBc, srcSz, su, sv, bc);
                sampleRGBBilinear(srcMr, srcSz, su, sv, mr);
                sampleRGBBilinear(srcNrm, srcSz, su, sv, nm);

                // Compute src world shading normal combining src interpolated normal + src tangent normal map
                Vec3 sn = normalize3(sNrm[j0] * bestBu + sNrm[j1] * bestBv + sNrm[j2] * bestBw);
                // Build tangent frame on src triangle
                Vec3 dp1 = sPos[j1] - sPos[j0], dp2 = sPos[j2] - sPos[j0];
                double du1 = sUvF[2*j1] - sUvF[2*j0], dv1 = sUvF[2*j1+1] - sUvF[2*j0+1];
                double du2 = sUvF[2*j2] - sUvF[2*j0], dv2 = sUvF[2*j2+1] - sUvF[2*j0+1];
                double det = du1 * dv2 - du2 * dv1;
                Vec3 swNorm = sn;
                if (std::fabs(det) > 1e-10) {
                    double rdet = 1.0 / det;
                    Vec3 st = (dp1 * dv2 - dp2 * dv1) * rdet;
                    Vec3 sbi = (dp2 * du1 - dp1 * du2) * rdet;
                    st = normalize3(st - sn * dot3(sn, st));
                    sbi = normalize3(sbi - sn * dot3(sn, sbi));
                    double nx = (nm[0] / 255.0) * 2.0 - 1.0;
                    double ny = (nm[1] / 255.0) * 2.0 - 1.0;
                    double nz = std::max(0.05, (nm[2] / 255.0) * 2.0 - 1.0);
                    swNorm = normalize3(st * nx + sbi * ny + sn * nz);
                }
                // Re-encode src world shading normal into dst tangent frame (dt, db, dn)
                double tx = dot3(swNorm, dt);
                double ty = dot3(swNorm, db);
                double tz = std::max(0.15, dot3(swNorm, dn));
                double tl = std::sqrt(tx*tx + ty*ty + tz*tz);
                tx /= tl; ty /= tl; tz /= tl;

                size_t pix = size_t(py) * dstSz + px;
                mask[pix] = 1;
                outBc[3*pix+0] = uint8_t(std::clamp(int(std::lround(bc[0])), 0, 255));
                outBc[3*pix+1] = uint8_t(std::clamp(int(std::lround(bc[1])), 0, 255));
                outBc[3*pix+2] = uint8_t(std::clamp(int(std::lround(bc[2])), 0, 255));
                outMr[3*pix+0] = 255;
                outMr[3*pix+1] = uint8_t(std::clamp(int(std::lround(mr[1])), 0, 255));
                outMr[3*pix+2] = uint8_t(std::clamp(int(std::lround(mr[2])), 0, 255));
                outNrm[3*pix+0] = uint8_t(std::clamp(int(std::lround((tx * 0.5 + 0.5) * 255.0)), 0, 255));
                outNrm[3*pix+1] = uint8_t(std::clamp(int(std::lround((ty * 0.5 + 0.5) * 255.0)), 0, 255));
                outNrm[3*pix+2] = uint8_t(std::clamp(int(std::lround((tz * 0.5 + 0.5) * 255.0)), 0, 255));
            }
        }
    }

    // 10-pass gutter dilation so mipmaps never bleed background into seams
    std::vector<uint8_t> nextMask = mask;
    std::vector<uint8_t> nBc = outBc, nMr = outMr, nNrm = outNrm;
    static const int dx[8] = {-1,0,1,-1,1,-1,0,1};
    static const int dy[8] = {-1,-1,-1,0,0,1,1,1};
    for (int pass = 0; pass < 10; ++pass) {
        bool any = false;
        for (int y = 0; y < dstSz; ++y) {
            for (int x = 0; x < dstSz; ++x) {
                size_t pix = size_t(y) * dstSz + x;
                if (mask[pix]) continue;
                int cnt = 0;
                int sbc[3]={0,0,0}, smr[3]={0,0,0}, snm[3]={0,0,0};
                for (int k = 0; k < 8; ++k) {
                    int nx = x + dx[k], ny = y + dy[k];
                    if (nx < 0 || nx >= dstSz || ny < 0 || ny >= dstSz) continue;
                    size_t np = size_t(ny) * dstSz + nx;
                    if (!mask[np]) continue;
                    cnt++;
                    for (int c = 0; c < 3; ++c) {
                        sbc[c] += outBc[3*np+c];
                        smr[c] += outMr[3*np+c];
                        snm[c] += outNrm[3*np+c];
                    }
                }
                if (cnt > 0) {
                    any = true;
                    nextMask[pix] = 1;
                    for (int c = 0; c < 3; ++c) {
                        nBc[3*pix+c] = uint8_t(sbc[c] / cnt);
                        nMr[3*pix+c] = uint8_t(smr[c] / cnt);
                        nNrm[3*pix+c] = uint8_t(snm[c] / cnt);
                    }
                }
            }
        }
        mask = nextMask; outBc = nBc; outMr = nMr; outNrm = nNrm;
        if (!any) break;
    }

    auto writeRaw = [&](const std::string& p, const std::vector<uint8_t>& buf) {
        std::ofstream f(p, std::ios::binary);
        f.write((char*)buf.data(), buf.size());
    };
    writeRaw(outBcPath, outBc);
    writeRaw(outMrPath, outMr);
    writeRaw(outNrmPath, outNrm);
    size_t covered = 0;
    for (uint8_t m : mask) if (m) covered++;
    std::cout << "Bake DONE: dst=" << dstSz << "x" << dstSz << " covered=" << covered << "/" << (size_t(dstSz)*dstSz) << "\n";
    return 0;
}

// =========================================================================
// Outer-Surface Radial-Raycast Shrinkwrap Retopology (Genus-5032 -> Genus-1)
// =========================================================================
// Casts inward radial rays from r=28m toward +Z axis (0,0,z) at every (theta_i, z_j)
// against the 396k-triangle G_raw mesh to sample Hunyuan's TRUE outer sculpted armor
// surface r_outer(theta, z), paired with a clean r_inner_flat=16.20m octagonal inner
// mounting sleeve so permanent fixed core liner (15.95m) is never encroached.
static int runRetopo(const std::string& srcMeshPath, const std::string& outRadBinPath, int nTheta, int nZ) {
    std::ifstream fs(srcMeshPath, std::ios::binary);
    if (!fs) { std::cerr << "Cannot open " << srcMeshPath << "\n"; return 1; }
    int32_t sNV = 0, sNT = 0;
    fs.read((char*)&sNV, 4); fs.read((char*)&sNT, 4);
    std::vector<float> sPosF(sNV*3), sNrmF(sNV*3), sUvF(sNV*2);
    std::vector<int32_t> sIdx(sNT*3);
    fs.read((char*)sPosF.data(), sNV*3*4);
    fs.read((char*)sNrmF.data(), sNV*3*4);
    fs.read((char*)sUvF.data(), sNV*2*4);
    fs.read((char*)sIdx.data(), sNT*3*4);
    fs.close();

    // Bin triangles by Z slice (1.0 m bins across [0, 32]) for instant raycast!
    const int nZBin = 32;
    std::vector<std::vector<int32_t>> zBins(nZBin);
    for (int ti = 0; ti < sNT; ++ti) {
        double za = sPosF[3*sIdx[3*ti]+2], zb = sPosF[3*sIdx[3*ti+1]+2], zc = sPosF[3*sIdx[3*ti+2]+2];
        int b0 = std::clamp(int(std::floor(std::min({za, zb, zc}))), 0, nZBin - 1);
        int b1 = std::clamp(int(std::floor(std::max({za, zb, zc}))), 0, nZBin - 1);
        for (int b = b0; b <= b1; ++b) zBins[b].push_back(ti);
    }

    // Ray-triangle Moller-Trumbore: origin O = (28*c, 28*s, z), dir D = (-c, -s, 0) -> hit r = 28 - t!
    std::vector<float> rGrid((nZ + 1) * nTheta, 0.0f);
    std::vector<uint8_t> hitMask((nZ + 1) * nTheta, 0);
    int hits = 0;
    for (int iz = 0; iz <= nZ; ++iz) {
        double z = (iz == 0) ? 0.08 : (iz == nZ ? 31.92 : (32.0 * iz / double(nZ)));
        int bz = std::clamp(int(std::floor(z)), 0, nZBin - 1);
        const auto& cands = zBins[bz];
        for (int it = 0; it < nTheta; ++it) {
            double ang = (2.0 * M_PI * it) / double(nTheta);
            double ca = std::cos(ang), sa = std::sin(ang);
            Vec3 O{28.0 * ca, 28.0 * sa, z};
            Vec3 D{-ca, -sa, 0.0};
            double bestT = 1e18;
            for (int ti : cands) {
                int i0 = sIdx[3*ti], i1 = sIdx[3*ti+1], i2 = sIdx[3*ti+2];
                Vec3 a{sPosF[3*i0], sPosF[3*i0+1], sPosF[3*i0+2]};
                Vec3 b{sPosF[3*i1], sPosF[3*i1+1], sPosF[3*i1+2]};
                Vec3 c{sPosF[3*i2], sPosF[3*i2+1], sPosF[3*i2+2]};
                double zmin = std::min({a.z, b.z, c.z}), zmax = std::max({a.z, b.z, c.z});
                if (z < zmin - 1e-6 || z > zmax + 1e-6) continue;
                Vec3 e1 = b - a, e2 = c - a;
                Vec3 pvec = cross3(D, e2);
                double det = dot3(e1, pvec);
                if (std::fabs(det) < 1e-10) continue;
                double invDet = 1.0 / det;
                Vec3 tvec = O - a;
                double u = dot3(tvec, pvec) * invDet;
                if (u < -1e-6 || u > 1.0 + 1e-6) continue;
                Vec3 qvec = cross3(tvec, e1);
                double v = dot3(D, qvec) * invDet;
                if (v < -1e-6 || u + v > 1.0 + 1e-6) continue;
                double t = dot3(e2, qvec) * invDet;
                if (t > 0.0 && t < 12.0 && t < bestT) bestT = t;
            }
            if (bestT < 1e17) {
                double rHit = 28.0 - bestT;
                rGrid[iz * nTheta + it] = float(std::clamp(rHit, 17.6, 25.4));
                hitMask[iz * nTheta + it] = 1;
                hits++;
            }
        }
    }
    // Fill any rare grazing miss from nearest angular/axial neighbors
    for (int pass = 0; pass < 4; ++pass) {
        auto nextR = rGrid;
        auto nextM = hitMask;
        for (int iz = 0; iz <= nZ; ++iz) {
            for (int it = 0; it < nTheta; ++it) {
                if (hitMask[iz * nTheta + it]) continue;
                double sum = 0; int cnt = 0;
                for (int dz = -1; dz <= 1; ++dz) {
                    int nz = iz + dz;
                    if (nz < 0 || nz > nZ) continue;
                    for (int dt = -1; dt <= 1; ++dt) {
                        int nt = (it + dt + nTheta) % nTheta;
                        if (hitMask[nz * nTheta + nt]) { sum += rGrid[nz * nTheta + nt]; cnt++; }
                    }
                }
                if (cnt > 0) { nextR[iz * nTheta + it] = float(sum / cnt); nextM[iz * nTheta + it] = 1; }
            }
        }
        rGrid = nextR; hitMask = nextM;
    }
    std::ofstream fout(outRadBinPath, std::ios::binary);
    fout.write((char*)rGrid.data(), rGrid.size() * 4);
    fout.close();
    std::cout << "Retopo raycast DONE: hits=" << hits << "/" << ((nZ+1)*nTheta) << "\n";
    return 0;
}

int main(int argc, char** argv) {
    if (argc < 2) { std::cerr << "Usage: qem_and_bake <decimate|bake|bake_cage|retopo> ...\n"; return 1; }
    std::string cmd = argv[1];
    if (cmd == "decimate" && argc == 6) {
        return runDecimate(argv[2], argv[3], std::atoi(argv[4]), std::atof(argv[5]));
    }
    if (cmd == "bake" && argc == 12) {
        return runBake(argv[2], argv[3], argv[4], argv[5], std::atoi(argv[6]), argv[7], argv[8], argv[9], argv[10], std::atoi(argv[11]), false);
    }
    if (cmd == "bake_cage" && argc == 12) {
        return runBake(argv[2], argv[3], argv[4], argv[5], std::atoi(argv[6]), argv[7], argv[8], argv[9], argv[10], std::atoi(argv[11]), true);
    }
    if (cmd == "retopo" && argc == 6) {
        return runRetopo(argv[2], argv[3], std::atoi(argv[4]), std::atoi(argv[5]));
    }
    std::cerr << "Invalid arguments\n";
    return 1;
}
