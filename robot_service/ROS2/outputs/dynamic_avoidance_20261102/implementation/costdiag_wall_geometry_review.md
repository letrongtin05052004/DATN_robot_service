# Native footprint boundary attribution — baseline fail51.035

**Three recorded representative predicted footprints collide with upper lethal wall row, not lower observed-body disk. Current footprint at T0 is253 and has no lethal boundary hit.** This supports wall-directed future corner collision in these representatives, not current footprint collision or universal attribution across all1800 candidates. No product/map/simulation mutation.

## Independent replay

Read `live/launch_costdiag_base.log` raw hex rasters and polygons, checked against root's `implementation/costdiag_geometry.json`. Matched1.3.13 FootprintCollisionChecker source saved as `footprint_collision_checker_1_3_13.cpp`: worldToMap each vertex, rasterize polygon edges via installed nav2_util::LineIterator including endpoints, return max boundary cell cost with early254 return; it does not fill polygon interior.

Runnable `replay_costdiag_boundary.py` replays those semantics. Separate tiny outputs-only `check_native_line_iterator.cpp` compiled against installed native header; all16 polygon edges produce exactly same ordered cell walks as Python replay. Result artifact `costdiag_boundary_replay.json`. These are offline checks, not production build or controller changes.

| Record | Boundary cells | Native-semantics max | All lethal boundary cells (map indices) | Lethal cell centers odom |
|---|---:|---:|---|---|
|T0|43|253|none|none|
|REP_0,b0,k25,t1.30|38|254|(69,69)|(2.675,.675)|
|REP_1,b896,k29,t1.50|39|254|(69,69),(70,69)|(2.675,.675),(2.725,.675)|
|REP_2|39|254|(69,69)|(2.675,.675)|

Candidate corner maximum y=.657–.663 lies inside lethal row cell extent y[.650,.700), whose centers are.675. It need not reach cell center. All representatives have **zero boundary hits** on lower lethal cells centered y−.075/−.125. Current T0 raster has no254 anywhere, reproduces fp253; installed native CostCritic with consider_footprint=true does not classify253 footprint score as collision.

Offline isolation only: replace upper-row254 costs by253 **in copied decoded raster**, leave every lower/body lethal cell unchanged. Representative footprint scores all become253. This establishes upper lethal cells necessary for recorded representative collision predicate; nothing was removed from live costmap. Enumerating all256 independent vertex coordinate ±.00050001 extreme variants (logged polygons rounded.001) preserves upper-only254 collision for each representative and no lower hits. T0 remains nonlethal. This quantifies polygon-rounding robustness with logged map origin/res held fixed.

## Wall versus body geometry

Supplied guard51.0 map_from_odom `[7.993902694,10.492101354,−3.138947260]` maps lethal centers to world `(5.32070,9.81003)` and `(5.27070,9.80990)`. Slight difference from preliminary9.817 estimate; the.05m cells span physical wall face y9.825. Physical scene southern wall at this x is centered9.75,thickness.15, face9.825; row lies across that wall boundary.

Supplied observed body odom `(2.877538,−.437327)`,radius.4: upper-hit center distances1.13062 and1.12274m. Even nearest corners of these .05m cells remain far outside.4m disk. Lower lethal row centers near y−.075 are close to body envelope instead. Thus upper witness cannot be explained by **that contemporaneous observed body disk**, and wall alignment provides strong geometric wall attribution.

Master raster lacks layer provenance: cannot prove which layer wrote each254 cell, rule out other/stale contributors, or turn geometry into a source-code attribution. Guard timestamp51.0 versus fail51.035 is near-aligned, not exact sensor snapshot. Raster boundary evidence establishes collision location independently of body fit; exact layer ownership would need layer-specific evidence if disputed.

## Scope and conclusion

Fail header says native all1800 sampled candidates collide.225 strided representatives all fp-mediated, first-hit indices17–34 (future times.90–1.75s atdt.05); only3 full candidate rasters recorded. Therefore wall collision is directly demonstrated for these3, not all225 or1800. Histograms alone cannot extend location attribution. Native predicate sees grid cell intersection rather than continuous physical polygon-wall penetration; this review does not equate them or justify deleting wall cells.

Baseline goal/Home success and strict speed failure remain unchanged: crawl51.191–51.596,min.258789; straight15.129s passes. Evidence favors diagnosing future corner sweep into wall during passing over current body-overlap theory for these representatives. No collision-cost, guidance, footprint, margin or tracker fix is authorized/proven by this geometry check.
