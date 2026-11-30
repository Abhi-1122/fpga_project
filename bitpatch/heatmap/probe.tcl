# probe.tcl: frame address of single LUT INIT bits at known sites (device geometry: SLICE_X/Y -> SLR, row, column; row orientation).
# Empty design with 40 placed LUT6 cells (5 X positions x 8 heights).  Run 0: all INIT 0 (reference bitstream).  Runs 1..6: INIT bit 0
# set in the cells whose index has bit k set; each written as a difference bitstream against run 0.  probe.py decodes the six files.
# usage: vivado -mode batch -source probe.tcl    (writes ref.bit, d1.bit .. d6.bit, probe_cells.txt in the current directory)
link_design -part xcu50-fsvh2104-2-e -name probe
set cells {}
set f [open probe_cells.txt w]
set n 0
foreach x {10 60 110 160 210} {
  foreach y {10 70 130 190 250 310 370 430} {
    set s [get_sites -quiet SLICE_X${x}Y${y}]
    if {$s eq ""} { puts "NOSITE $x $y"; continue }
    set c [create_cell -reference LUT6 lut_$n]
    place_cell $c $s/A6LUT
    set_property INIT 64'h0 $c
    lappend cells $c
    puts $f "$n [get_property NAME $s]"
    incr n
  }
}
close $f
puts "PLACED $n"
set_property DONT_TOUCH 1 [get_cells lut_*]
set_property IS_LOC_FIXED 1 [get_cells lut_*]
catch {place_design}
catch {route_design}
set_property SEVERITY {Warning} [get_drc_checks]
write_bitstream -force ref.bit
for {set k 0} {$k < 6} {incr k} {
  set i 0
  foreach c $cells {
    set_property INIT [expr {($i >> $k) & 1 ? "64'h1" : "64'h0"}] $c
    incr i
  }
  write_bitstream -force -reference_bitfile ref.bit d[expr {$k+1}].bit
}
