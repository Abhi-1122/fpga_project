# env: SRC (dir with top.v), WRAP (rtw_axis.v), XO (output). Packages rtw_axis as an ap_ctrl_none RTL kernel (copy of r1/hw/pack.tcl; Verilog sources, 3 stream interfaces).
set tag [file rootname [file tail $::env(XO)]]
create_project kp_$tag ./kp_$tag -part xcu50-fsvh2104-2-e -force
add_files [list $::env(SRC)/top.v $::env(WRAP)]
set_property top rtw_axis [current_fileset]
update_compile_order -fileset sources_1
ipx::package_project -root_dir ./ip_$tag -vendor iiit.ac.in -library kernel -taxonomy /KernelIP -import_files -set_current true
set c [ipx::current_core]
foreach b {s_axis s_wr_axis m_axis} { ipx::associate_bus_interfaces -busif $b -clock ap_clk $c }
set_property sdx_kernel true $c
set_property sdx_kernel_type rtl $c
ipx::update_checksums $c
ipx::save_core $c
puts "BUSIFS [llength [ipx::get_bus_interfaces -of $c]]"
package_xo -force -xo_path $::env(XO) -kernel_name rtw_axis -ip_directory ./ip_$tag -ctrl_protocol ap_ctrl_none
