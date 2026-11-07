#include <cassert>
#include <iostream>
#include "adam_corridor_controller/detour_gate_logic.hpp"
using namespace adam_corridor_controller;
int main() {
  DetourGateLogic gate;
  std::vector<Point2D> direct, detour;
  for (int i = 0; i <= 30; ++i) direct.push_back({double(i), 0.});
  for (int i = 0; i <= 90; ++i) detour.push_back({0., double(i)});
  gate.update(0., {0., 0., 0.}, direct, {});
  double x = 1.;
  gate.update(1., {0., 0., 0.}, detour, {{x, 0.}});
  for (int i = 1; i <= 100; ++i) {
    const double t = 1. + i * .05;
    // A 20 Hz BT sees a held position, updated by an 8 Hz body topic.
    x = 1. + .35 * (int((t - 1.) * 8.) / 8.);
    gate.update(t, {x - 1., 0., 0.}, detour, {{x, 0.}});
  }
  assert(gate.isHolding());
  assert(gate.isBodyMovingAway());
  assert(gate.stationaryHoldDuration() < .75);
  for (int i = 1; i <= 260 && gate.isHolding(); ++i)
    gate.update(6. + i * .05, {x - 1., 0., 0.}, detour, {{x, 0.}});
  assert(!gate.isHolding());
  std::cout << "20Hz/8Hz moving hold + genuine stationary timeout PASS\n";
}
