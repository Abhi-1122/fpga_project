# vivado_diffbits.tcl: (1) template bitstream T0.bit, (2) Vivado difference bitstreams
# (write_bitstream -cell level0_i/ulp -reference_bitfile T0.bit) for the patch files listed in env PATCHES.
# env: IN=routed.dcp  OUT=<dir>  PATCHES="name=file name=file"   (the DCP holds the template contents, so each patch is template -> set)
set in $::env(IN); set out $::env(OUT); file mkdir $out
proc ms {t} { return [expr {[clock milliseconds]-$t}] }
set T0 [clock milliseconds]
open_checkpoint $in; puts "TIMING open_checkpoint [ms $T0] ms"
foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *kan_axis_1/*}] { set idx([lindex [split [get_property NAME $c] /] end]) $c }
set t [clock milliseconds]
set rc [catch { write_bitstream -force -cell level0_i/ulp $out/T0.bit } msg]
puts "RUN T0 write_ms [ms $t] rc $rc"; if {$rc} { puts "RUNERR T0 $msg" }
foreach ent $::env(PATCHES) {
  lassign [split $ent =] name pf
  set fh [open $pf]
  foreach line [split [read $fh] "\n"] { if {$line ne ""} { set_property INIT [lindex $line 1] $idx([lindex $line 0]) } }
  close $fh
  set t [clock milliseconds]
  set rc [catch { write_bitstream -force -cell level0_i/ulp -reference_bitfile $out/T0.bit $out/diff_$name.bit } msg]
  puts "DIFFBIT $name rc $rc ms [ms $t]"; if {$rc} { puts "DIFFERR $name $msg" }
  # restore template contents is not needed: every patch file sets all cells
}
puts "TIMING session_total [ms $T0] ms"
