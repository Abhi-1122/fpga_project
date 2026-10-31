# learn.tcl: one persistent Vivado session, many INIT assignments, one write_bitstream per assignment.
# env: IN=routed.dcp  RUNS=<dir with manifest.txt, run_<name>.txt>  OUT=<dir for .bit files and logs>
set in $::env(IN); set runs $::env(RUNS); set out $::env(OUT)
file mkdir $out
proc ms {t} { return [expr {[clock milliseconds]-$t}] }
set T0 [clock milliseconds]
set t [clock milliseconds]; open_checkpoint $in; puts "TIMING open_checkpoint [ms $t] ms"
set t [clock milliseconds]
foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *kan_axis_1/*}] { set idx([lindex [split [get_property NAME $c] /] end]) $c }
puts "INDEXED [array size idx] [ms $t] ms"
# cell facts: leaf name, LOC, BEL, template INIT, number of connected input pins
set f [open $out/cells_info.txt w]
foreach n [lsort [array names idx]] {
  set c $idx($n)
  set nin -1; catch { set nin [llength [get_pins -quiet -of_objects $c -filter {DIRECTION == IN && IS_CONNECTED}]] }
  puts $f "$n [get_property LOC $c] [get_property BEL $c] [get_property INIT $c] $nin"
}
close $f
# manifest
set mf [open $runs/manifest.txt]; set man {}
foreach line [split [read $mf] "\n"] { if {$line ne ""} { lappend man $line } }; close $mf
foreach ent $man {
  lassign $ent name cls
  set pf $runs/run_$name.txt
  set t [clock milliseconds]; set nset 0
  if {[file exists $pf]} {
    set fh [open $pf]
    foreach line [split [read $fh] "\n"] { if {$line ne ""} { set_property INIT [lindex $line 1] $idx([lindex $line 0]); incr nset } }
    close $fh
  }
  set tset [ms $t]
  set t [clock milliseconds]
  set rc [catch { write_bitstream -force -cell level0_i/ulp $out/$name.bit } msg]
  puts "RUN $name $cls set_cells $nset set_ms $tset write_ms [ms $t] rc $rc"
  if {$rc} { puts "RUNERR $name $msg" }
}
# A6: difference bitstream against the template bitstream T0 with contents A (may be unsupported for -cell)
set pf $runs/run_A.txt
if {[file exists $pf] && [file exists $out/T0.bit]} {
  set fh [open $runs/run_Brand.txt]
  foreach line [split [read $fh] "\n"] { if {$line ne ""} { set_property INIT [lindex $line 1] $idx([lindex $line 0]) } }
  close $fh
  set fh [open $pf]
  foreach line [split [read $fh] "\n"] { if {$line ne ""} { set_property INIT [lindex $line 1] $idx([lindex $line 0]) } }
  close $fh
  set t [clock milliseconds]
  set rc [catch { write_bitstream -force -cell level0_i/ulp -reference_bitfile $out/T0.bit $out/diffA.bit } msg]
  puts "DIFFBIT rc $rc ms [ms $t]"
  puts "DIFFMSG $msg"
}
puts "TIMING session_total [ms $T0] ms"
