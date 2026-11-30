# geom.tcl: device geometry of xcu50-fsvh2104-2-e (no design): SLRs, clock regions, tile columns of one clock region row.
# usage: vivado -mode batch -source geom.tcl    (writes geom_xcu50.txt in the current directory)
link_design -part xcu50-fsvh2104-2-e -name geom
set f [open geom_xcu50.txt w]
foreach s [get_slrs] {
  puts $f "SLR [get_property NAME $s] MASTER [get_property IS_MASTER $s] CRS [lsort [get_property NAME [get_clock_regions -of_objects $s]]]"
}
foreach cr [get_clock_regions] {
  puts $f "CR [get_property NAME $cr] row [get_property ROW_INDEX $cr] col [get_property COLUMN_INDEX $cr] slr [get_property NAME [get_slrs -of_objects $cr]]"
}
# tile columns of clock regions X0Y0 and X0Y4 (first row of each SLR): X coordinate and type, one line per tile column
foreach crn {X0Y0 X0Y4} {
  set cr [get_clock_regions $crn]
  array unset seen
  foreach t [get_tiles -of_objects $cr] {
    set x [get_property COLUMN $t]; set ty [get_property TILE_TYPE $t]
    set seen($x,$ty) 1
  }
  foreach k [lsort -dictionary [array names seen]] { puts $f "TILECOL $crn $k" }
}
close $f
