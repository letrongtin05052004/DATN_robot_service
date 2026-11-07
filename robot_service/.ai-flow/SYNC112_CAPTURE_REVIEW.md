# G09 — actualcapture112, chưa có verdict lệch miệng/phụ đề

`artifacts/session_context_20261018/sync112_terms065/`: realproductionsharedboosted_mic dsnoop180s;5603callback,2868736frames/16000=179.296s WAV,5737516bytes; status0ALL,ADCmonotonicALL. Video77115228bytes/compositor50.917fps9178frames; WS193messages. Notexternaldisplaycamera. NoCPU/ALSA/gain/configchanges.

Clockbefore best Pi offset-31.596msuncertainty2.527ms; tablet-303.972msuncertainty8.883ms. After Pi-33.386msuncertainty2.047ms;tablet-308.947msuncertainty10.220ms. Useinterpolationwithbounds, neverfixedoffsetforever. PortAudio_time-Pythonmonomid=-0.000649ms atfinish.

Criticalmeasurementissue: ADCspan179.9785215s vsuniformconcatenatedWAV179.264s betweenfirst/lastcallback. Suminterbuffergaps0.7145215s; max0.857msperbuffer,p950.131ms,min-0.014ms. No >5msgap/nooverflowflags. This provesuniformWAVindex/16000+t0 woulddrift714.5ms; notproofspeakerdrift. Artifact `sync_adc_map114.py` piecewiseADCsampleclock+selfcheckPASS preservesrecordedgaps; notusedformeasuredp95yet. Callback37.1875mslagfirst/32.875mslast isbufferlatency, notclockuncertainty.

Video frame40s actualoverlay17:20:42.253, visibleprogressivecaption `Adam chưa rõ "Thái Lan"` (screenshot sync112_frame40.png). OneframeNOTsyncPASS. Need correlate actualTTSreferenceagainstphysicalmic andmapvisualword/visemetransitions viaactualframestamps. Captured112doesnotstoreoutputmedia; optin `capture_sync112.py --save-output-audio` addedfornexttrial, onlyTTSaudio+safeactualmessageIDs notsecrets. Selfcheckdecode/pathboundsPASS. Noaction/state/ACKinjection. Need qualifycompositorvsphysicalpixeluncertainty, noabsoluteclaimGeminisuggests.

G09OPEN. No p95valueinvented, no appfixfrommeasurementyet.
