#!/usr/bin/env python3
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

def main():
    root = Path.cwd()
    cpp_candidates = [
        root / "src/adam_corridor_controller/src/predictive_critic.cpp",
        root / "predictive_critic.cpp",
    ]
    cpp_path = None
    for c in cpp_candidates:
        if c.exists():
            cpp_path = c
            break
    if cpp_path is None:
        for p in root.rglob("predictive_critic.cpp"):
            cpp_path = p
            break
    assert cpp_path and cpp_path.exists(), f"predictive_critic.cpp not found from {root}"

    src = cpp_path.read_text(encoding="utf-8")

    # Extract production snippets
    m_diag = re.search(r'(struct DiagBatch\s*\{[^}]+\};)', src)
    assert m_diag, "Snippet DiagBatch not found in production cpp"
    diag_batch_def = m_diag.group(1)

    m_vx_end = re.search(r'(const bool dt_finite\s*=\s*std::isfinite\(data\.model_dt\).*?: 0;)', src, re.DOTALL)
    assert m_vx_end, "Snippet vx_end not found in production cpp"
    vx_end_snippet = m_vx_end.group(1)

    m_vx_eval = re.search(r'(bool b_vx_valid\s*=\s*dt_finite&&vx_tensor_ok&&\(vx_end>1\);.*?if\(!b_vx_valid\)\{b_vx1=0\.;b_min_vx_1s=0\.;\})', src, re.DOTALL)
    assert m_vx_eval, "Snippet vx_eval not found in production cpp"
    vx_eval_snippet = m_vx_eval.group(1)

    m_gaps = re.search(r'(for\(size_t i=0;i<steps;i\+=2\)\{\s*const double x=data\.trajectories\.x\(b,i\).*?maximum=std::max\(maximum,cost\);sum\+=cost;\+\+count;\s*\})', src, re.DOTALL)
    assert m_gaps, "Snippet gaps loop not found in production cpp"
    gaps_snippet = m_gaps.group(1)

    m_b_valid = re.search(r'(const bool b_valid=b_vx_valid&&b_gaps_valid&&std::isfinite\(native\).*?diags\[b\]=\{native,b_min_gap_cv,b_min_cv_track,b_min_cv_step,b_min_cv_time,b_min_gap_held,b_min_vx_1s,b_vx1,b_valid\};)', src, re.DOTALL)
    assert m_b_valid, "Snippet b_valid not found in production cpp"
    b_valid_snippet = m_b_valid.group(1)

    m_agg = re.search(r'(size_t n_valid=0,n_invalid=0;.*?if\(d\.native_pre<1e6\)\+\+n_cost_screened_held;\s*\}\s*\}\s*\})', src, re.DOTALL)
    assert m_agg, "Snippet aggregation loop not found in production cpp"
    aggregate_snippet = m_agg.group(1)

    # Build C++ test using extracted production snippets
    cpp_test = f"""#include <iostream>
#include <cassert>
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include <limits>

namespace adam_corridor_controller {{
 double predictedGap(double x, double y, double yaw, double px, double py, double vx, double vy, double t, double r) {{
  if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(yaw) ||
      !std::isfinite(px) || !std::isfinite(py) || !std::isfinite(vx) ||
      !std::isfinite(vy) || !std::isfinite(t) || !std::isfinite(r)) {{
   return std::numeric_limits<double>::quiet_NaN();
  }}
  return std::hypot(x - (px + vx * t), y - (py + vy * t)) - r;
 }}
 double predictivePenalty(double gap, double pref, double crit) {{
  return gap < crit ? 2e5 : (gap < pref ? 10.0 : 0.0);
 }}
}}

struct Speed {{
 struct {{ double x = 0.; double y = 0.; }} linear;
 struct {{ double z = 0.; }} angular;
}};

struct VxTensor {{
 int dim = 2;
 size_t s0 = 0;
 size_t s1 = 0;
 std::vector<double> data;
 int dimension() const {{ return dim; }}
 size_t shape(int d) const {{ return d == 0 ? s0 : s1; }}
 double operator()(size_t b, size_t i) const {{ return data[b * s1 + i]; }}
}};

struct TrajTensor {{
 size_t s0 = 0;
 size_t s1 = 0;
 std::vector<double> x_data;
 std::vector<double> y_data;
 std::vector<double> yaw_data;
 double x(size_t b, size_t i) const {{ return x_data[b * s1 + i]; }}
 double y(size_t b, size_t i) const {{ return y_data[b * s1 + i]; }}
 double yaws(size_t b, size_t i) const {{ return yaw_data[b * s1 + i]; }}
}};

struct CostsVec {{
 std::vector<float> data;
 float & operator()(size_t b) {{ return data[b]; }}
 float operator()(size_t b) const {{ return data[b]; }}
}};

struct State {{
 VxTensor vx;
 Speed speed;
}};

struct CriticData {{
 float model_dt = 0.05f;
 State state;
 TrajTensor trajectories;
 CostsVec costs;
 bool fail_flag = false;
}};

{diag_batch_def}

void test_window_clamp_and_dt() {{
 CriticData data;
 size_t batches = 4;
 size_t steps = 50;
 data.model_dt = 0.05f;
 data.state.vx.dim = 2;
 data.state.vx.s0 = batches;
 data.state.vx.s1 = steps;
 data.state.vx.data.assign(batches * steps, 0.5);

 // 1a: horizon > 1s -> ceil(1/0.05)=20 -> vx_end=21
 {{
  {vx_end_snippet}
  assert(dt_finite);
  assert(vx_tensor_ok);
  assert(vx_end == 21);
 }}

 // 1b: short horizon < 1s -> steps=10 -> vx_end=10
 {{
  size_t steps = 10;
  data.state.vx.s1 = steps;
  {vx_end_snippet}
  assert(dt_finite);
  assert(vx_tensor_ok);
  assert(vx_end == 10);
 }}

 // 1c: invalid dt (<= 0 or non-finite)
 for (float bad_dt : {{-0.05f, 0.0f, std::numeric_limits<float>::quiet_NaN(), std::numeric_limits<float>::infinity()}}) {{
  data.model_dt = bad_dt;
  data.state.vx.s1 = steps;
  {vx_end_snippet}
  assert(!dt_finite);
  assert(vx_end == 0);
 }}

 // 1d: invalid tensor shape or dimension
 data.model_dt = 0.05f;
 data.state.vx.dim = 1;
 {{
  {vx_end_snippet}
  assert(!vx_tensor_ok);
  assert(vx_end == 0);
 }}
 data.state.vx.dim = 2;
 data.state.vx.s0 = batches - 1;
 {{
  {vx_end_snippet}
  assert(!vx_tensor_ok);
  assert(vx_end == 0);
 }}
}}

void test_vx_eval() {{
 CriticData data;
 size_t batches = 4;
 size_t steps = 50;
 data.model_dt = 0.05f;
 data.state.vx.dim = 2;
 data.state.vx.s0 = batches;
 data.state.vx.s1 = steps;
 data.state.vx.data.assign(batches * steps, 0.5);
 {vx_end_snippet}

 // 2a: startup (col 0 = 0.0, col 1..20 = 0.5) -> col 0 skipped
 size_t b = 0;
 data.state.vx.data[b * steps + 0] = 0.0;
 for (size_t i = 1; i < steps; ++i) data.state.vx.data[b * steps + i] = 0.5;
 {{
  {vx_eval_snippet}
  assert(b_vx_valid);
  assert(std::abs(b_vx1 - 0.5) < 1e-6);
  assert(std::abs(b_min_vx_1s - 0.5) < 1e-6);
 }}

 // 2a_ramp: startup ramp (col 0 = 0.0, col 1 = 0.10, col 2..20 = 0.40)
 b = 0;
 data.state.vx.data[b * steps + 0] = 0.0;
 data.state.vx.data[b * steps + 1] = 0.10;
 for (size_t i = 2; i < steps; ++i) data.state.vx.data[b * steps + i] = 0.40;
 {{
  {vx_eval_snippet}
  assert(b_vx_valid);
  assert(std::abs(b_vx1 - 0.10) < 1e-6);
  assert(std::abs(b_min_vx_1s - 0.10) < 1e-6);
  std::vector<DiagBatch> diags = {{{{100.0, 0.5, 0, 0, 0.0, 0.5, b_min_vx_1s, b_vx1, b_vx_valid}}}};
  size_t batches = diags.size();
  double critical_ = 0.10;
  {aggregate_snippet}
  assert(n_valid == 1);
  assert(n_vx1_ge_030 == 0);
  assert(n_min1s_ge_030 == 0);
 }}

 // 2b: negative vx
 b = 1;
 data.state.vx.data[b * steps + 1] = -0.2;
 for (size_t i = 2; i < steps; ++i) data.state.vx.data[b * steps + i] = 0.4;
 {{
  {vx_eval_snippet}
  assert(b_vx_valid);
  assert(std::abs(b_vx1 - (-0.2)) < 1e-6);
  assert(std::abs(b_min_vx_1s - (-0.2)) < 1e-6);
 }}

 // 2c: NaN at vx1
 b = 2;
 data.state.vx.data[b * steps + 1] = std::numeric_limits<double>::quiet_NaN();
 {{
  {vx_eval_snippet}
  assert(!b_vx_valid);
  assert(b_vx1 == 0.0);
  assert(b_min_vx_1s == 0.0);
 }}

 // 2d: NaN later in window
 b = 3;
 data.state.vx.data[b * steps + 1] = 0.5;
 data.state.vx.data[b * steps + 5] = std::numeric_limits<double>::quiet_NaN();
 {{
  {vx_eval_snippet}
  assert(!b_vx_valid);
  assert(b_vx1 == 0.0);
  assert(b_min_vx_1s == 0.0);
 }}
}}

void test_gaps_and_partial_invalid() {{
 CriticData data;
 size_t batches = 2;
 size_t steps = 10;
 data.model_dt = 0.05f;
 data.state.vx.dim = 2;
 data.state.vx.s0 = batches;
 data.state.vx.s1 = steps;
 data.state.vx.data.assign(batches * steps, 0.5);

 data.trajectories.s0 = batches;
 data.trajectories.s1 = steps;
 data.trajectories.x_data.assign(batches * steps, 1.0);
 data.trajectories.y_data.assign(batches * steps, 0.0);
 data.trajectories.yaw_data.assign(batches * steps, 0.0);

 data.costs.data.assign(batches, 100.0f);
 std::vector<std::array<double, 5>> tracks = {{{{5.0, 0.0, -1.0, 0.0, 0.5}}}};
 double age = 0.05;
 double radius_ = 0.30;
 double preferred_ = 0.70;
 double critical_ = 0.10;

 std::vector<DiagBatch> diags(batches);
 {vx_end_snippet}

 // Batch 0: completely valid
 {{
  size_t b = 0;
  {vx_eval_snippet}
  double maximum=0.,sum=0.;size_t count=0;
  double b_min_gap_cv=1e9,b_min_gap_held=1e9;
  size_t b_min_cv_track=0,b_min_cv_step=0;
  double b_min_cv_time=0.;
  bool b_gaps_valid=!tracks.empty();
  {gaps_snippet}
  const double native=data.costs(b);
  {b_valid_snippet}
  assert(diags[0].valid);
  assert(diags[0].min_gap_cv > 0.0 && diags[0].min_gap_cv < 1e8);
  assert(diags[0].min_gap_held > 0.0 && diags[0].min_gap_held < 1e8);
 }}

 // Batch 1: NaN in trajectory x -> invalid
 data.trajectories.x_data[1 * steps + 2] = std::numeric_limits<double>::quiet_NaN();
 {{
  size_t b = 1;
  {vx_eval_snippet}
  double maximum=0.,sum=0.;size_t count=0;
  double b_min_gap_cv=1e9,b_min_gap_held=1e9;
  size_t b_min_cv_track=0,b_min_cv_step=0;
  double b_min_cv_time=0.;
  bool b_gaps_valid=!tracks.empty();
  {gaps_snippet}
  const double native=data.costs(b);
  {b_valid_snippet}
  assert(!diags[1].valid);
  assert(diags[1].min_gap_cv == 0.0);
  assert(diags[1].min_gap_held == 0.0);
 }}

 // Aggregation with partial-invalid
 {aggregate_snippet}
 assert(n_valid == 1);
 assert(n_invalid == 1);
}}

void test_aggregate_scenarios() {{
 size_t batches = 5;
 std::vector<DiagBatch> diags(batches);
 double critical_ = 0.10;

 // Batch 0: CVbad heldgood
 diags[0] = {{100.0, 0.05, 0, 0, 0.0, 0.25, 0.40, 0.40, true}};
 // Batch 1: both bad
 diags[1] = {{100.0, 0.04, 0, 0, 0.0, 0.04, 0.40, 0.40, true}};
 // Batch 2: both good, but native collision (>= 1e6)
 diags[2] = {{1.5e6, 0.30, 0, 0, 0.0, 0.30, 0.40, 0.40, true}};
 // Batch 3: both good, native clear (< 1e6)
 diags[3] = {{150.0, 0.35, 0, 0, 0.0, 0.35, 0.40, 0.40, true}};
 // Batch 4: invalid batch
 diags[4] = {{0.0, 0.0, 0, 0, 0.0, 0.0, 0.0, 0.0, false}};

 {aggregate_snippet}
 assert(n_valid == 4);
 assert(n_invalid == 1);
 assert(n_vx1_ge_030 == 4);
 assert(n_min1s_ge_030 == 4);
 assert(n_min1s_ge_030_gapcv_ge_crit == 2);  // Batch 2 and 3
 assert(n_cost_screened_cv == 1);             // Batch 3 only
 assert(n_min1s_ge_030_gapheld_ge_crit == 3); // Batch 0, 2, 3
 assert(n_cost_screened_held == 2);           // Batch 0, 3
}}

int main() {{
 test_window_clamp_and_dt();
 test_vx_eval();
 test_gaps_and_partial_invalid();
 test_aggregate_scenarios();
 std::cout << "STAGE_A_DIAG_REGRESSION_PASS\\n";
 return 0;
}}
"""

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_cpp = Path(tmpdir) / "test_diag.cpp"
        tmp_bin = Path(tmpdir) / "test_diag"
        tmp_cpp.write_text(cpp_test, encoding="utf-8")

        compile_cmd = ["g++", "-std=c++17", "-O2", str(tmp_cpp), "-o", str(tmp_bin)]
        res = subprocess.run(compile_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print("G++ compilation failed:", file=sys.stderr)
            print(res.stderr, file=sys.stderr)
            sys.exit(1)

        run_res = subprocess.run([str(tmp_bin)], capture_output=True, text=True)
        if run_res.returncode != 0:
            print("Test execution failed:", file=sys.stderr)
            print(run_res.stderr, file=sys.stderr)
            sys.exit(run_res.returncode)

        print(run_res.stdout.strip())

    sys.exit(0)

if __name__ == "__main__":
    main()
