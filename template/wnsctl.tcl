foreach d {tmplA_routed.dcp pBrand_patched.dcp} {
  open_checkpoint $d
  set p [get_timing_paths -max_paths 1 -setup]
  puts "WNSCTL $d slack=[get_property SLACK $p] start=[get_property STARTPOINT_PIN $p] end=[get_property ENDPOINT_PIN $p] datapath=[get_property DATAPATH_DELAY $p] levels=[get_property LOGIC_LEVELS $p]"
  report_timing -max_paths 1 -file wnsctl_[file rootname $d].txt
  close_design
}
