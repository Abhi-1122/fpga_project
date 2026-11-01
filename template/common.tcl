# shared helpers for the R0 Vivado flows
set ::t0 [clock milliseconds]
proc stamp {msg} { puts "TIMING $msg [expr {[clock milliseconds]-$::t0}] ms (cumulative)" }
proc lap {msg t} { puts "TIMING $msg [expr {[clock milliseconds]-$t}] ms" }
proc dump_state {file} {
  set f [open $file w]
  foreach c [lsort [get_cells -hier -filter {PRIMITIVE_LEVEL == LEAF}]] {
    puts $f "CELL $c [get_property REF_NAME $c] [get_property LOC $c] [get_property BEL $c]"
  }
  foreach n [lsort [get_nets -hier -filter {TYPE == SIGNAL}]] {
    puts $f "NET $n [get_property ROUTE $n]"
  }
  close $f
}
proc route_summary {} {
  set s [report_route_status -return_string]
  set un 0; set er ?; set rt ?; set fr ?
  regexp {# of unrouted nets\.*\s*:\s*(\d+)} $s -> un
  regexp {# of nets with routing errors\.*\s*:\s*(\d+)} $s -> er
  regexp {# of routable nets\.*\s*:\s*(\d+)} $s -> rt
  regexp {# of fully routed nets\.*\s*:\s*(\d+)} $s -> fr
  puts "ROUTE routable=$rt fully_routed=$fr unrouted=$un errors=$er"
}
proc wns {} { return [get_property SLACK [get_timing_paths -max_paths 1]] }
