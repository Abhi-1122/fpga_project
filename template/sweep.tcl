# SRC=file.v NAME=x KIND=plain|tmpl PART=..
set part $::env(PART)
read_verilog $::env(SRC)
set flags [expr {$::env(KIND) eq "tmpl" ? "-no_lc" : ""}]
synth_design -top top -part $part -mode out_of_context {*}$flags
set u [report_utilization -return_string]
proc g {u pat} { if {[regexp $pat $u -> v]} {return $v}; return 0 }
set luts [g $u {\| CLB LUTs\*?\s+\|\s+(\d+)}]
set f7 [g $u {\| F7 Muxes\*?\s+\|\s+(\d+)}]
set f8 [g $u {\| F8 Muxes\*?\s+\|\s+(\d+)}]
set ff [g $u {\| CLB Registers\s+\|\s+(\d+)}]
set bram [g $u {\| Block RAM Tile\s+\|\s+(\d+)}]
puts "SWEEP_RESULT $::env(NAME) $::env(KIND) luts=$luts f7=$f7 f8=$f8 ff=$ff bram=$bram"
