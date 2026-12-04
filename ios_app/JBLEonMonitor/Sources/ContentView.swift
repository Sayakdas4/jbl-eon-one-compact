import SwiftUI

private let iosBg = Color.black
private let iosCard = Color(red: 0.11, green: 0.11, blue: 0.12)       // iOS #1C1C1E
private let iosCard2 = Color(red: 0.173, green: 0.173, blue: 0.18)    // iOS #2C2C2E
private let jblOrange = Color(red: 1.0, green: 0.25, blue: 0.04)      // JBL Pro Signature
private let jblAmber = Color(red: 1.0, green: 0.62, blue: 0.04)
private let iosBlue = Color(red: 0.04, green: 0.52, blue: 1.0)
private let iosGreen = Color(red: 0.19, green: 0.82, blue: 0.35)

struct ContentView: View {
    @EnvironmentObject var ble: EonBleManager

    var body: some View {
        TabView {
            MonitorHomeView()
                .tabItem { Label("Speaker", systemImage: "hifispeaker.fill") }

            MixerView()
                .tabItem { Label("Mixer", systemImage: "slider.horizontal.3") }

            OutputEqView()
                .tabItem { Label("EQ", systemImage: "chart.xyaxis.line") }

            ProSettingsView()
                .tabItem { Label("FX & Pro", systemImage: "dial.medium.fill") }
        }
        .tint(jblOrange)
        .preferredColorScheme(.dark)
    }
}

// MARK: - Shared JBL Header Badge & Components

struct JblBrandPill: View {
    var body: some View {
        HStack(spacing: 6) {
            Text("JBL")
                .font(.system(size: 13, weight: .black, design: .rounded))
                .foregroundStyle(.white)
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(jblOrange)
                .clipShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
            Text("EON ONE COMPACT")
                .font(.caption.weight(.bold))
                .foregroundStyle(.secondary)
        }
    }
}

// MARK: - Tab 1: Speaker Home & Monitor

struct MonitorHomeView: View {
    @EnvironmentObject var ble: EonBleManager
    @State private var showLogs = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    heroRingCard
                    quickModesCard
                    liveOverviewCard
                    telemetryLogCard
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .background(iosBg.ignoresSafeArea())
            .navigationTitle("Monitor")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    JblBrandPill()
                }
                ToolbarItem(placement: .topBarTrailing) {
                    if ble.isConnected {
                        Button { ble.locateSpeaker() } label: {
                            Image(systemName: "light.beacon.max.fill")
                                .foregroundStyle(jblOrange)
                        }
                    }
                }
            }
        }
    }

    private var heroRingCard: some View {
        let hr = ble.headroomStatus()
        let ringColor: Color = switch hr.level {
        case .green: iosGreen
        case .amber: jblAmber
        case .red: .red
        case .muted: .gray
        case .idle: Color.white.opacity(0.2)
        }

        return VStack(spacing: 14) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text(ble.isConnected ? ble.connectedName : "Speaker Offline")
                        .font(.headline)
                    Text(ble.isConnected ? "FW \(ble.state.firmware.isEmpty ? "--" : ble.state.firmware)" : ble.statusText)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                if ble.isConnected {
                    HStack(spacing: 6) {
                        Image(systemName: ble.state.acPower == true ? "bolt.fill" : "battery.75percent")
                            .foregroundStyle(ble.state.acPower == true ? iosGreen : jblAmber)
                        Text("\(ble.state.batteryPct)%")
                            .font(.subheadline.monospacedDigit().bold())
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(iosCard2)
                    .clipShape(Capsule())
                }
            }

            // Visual JBL Knob Ring Status + Master Volume Quick Control
            HStack(spacing: 16) {
                ZStack {
                    Circle()
                        .stroke(ringColor.opacity(0.22), lineWidth: 10)
                    Circle()
                        .trim(from: 0, to: ble.isConnected ? max(0.04, Double(ble.state.masterVol) / 32.0) : 0)
                        .stroke(ringColor, style: StrokeStyle(lineWidth: 10, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                    VStack(spacing: 2) {
                        Text(ble.isConnected ? ble.state.masterDbString() : "-- dB")
                            .font(.system(size: 16, weight: .bold, design: .rounded).monospacedDigit())
                        Text("MASTER")
                            .font(.system(size: 9, weight: .bold))
                            .foregroundStyle(.secondary)
                    }
                }
                .frame(width: 92, height: 92)

                VStack(alignment: .leading, spacing: 6) {
                    Text(hr.badge)
                        .font(.caption.bold())
                        .padding(.horizontal, 10)
                        .padding(.vertical, 4)
                        .background(ringColor.opacity(0.2))
                        .foregroundStyle(ringColor)
                        .clipShape(Capsule())

                    Text(hr.detail)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }

            // Scan / Connect / Sync / Disconnect Bar
            HStack(spacing: 10) {
                Button {
                    ble.startScan()
                } label: {
                    Label(ble.isScanning ? "Scanning..." : "Scan", systemImage: "dot.radiowaves.left.and.right")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .tint(jblOrange)

                if ble.isConnected {
                    Button {
                        ble.refreshAll()
                    } label: {
                        Label("Sync", systemImage: "arrow.clockwise")
                    }
                    .buttonStyle(.bordered)

                    Button(role: .destructive) {
                        ble.disconnect()
                    } label: {
                        Label("Disconnect", systemImage: "xmark.circle")
                    }
                    .buttonStyle(.bordered)
                }
            }

            if !ble.isConnected && !ble.discovered.isEmpty {
                VStack(spacing: 8) {
                    ForEach(ble.discovered) { item in
                        Button {
                            ble.connect(item)
                        } label: {
                            HStack {
                                Image(systemName: "hifispeaker.2.fill")
                                    .foregroundStyle(jblOrange)
                                VStack(alignment: .leading) {
                                    Text(item.name).font(.subheadline.bold())
                                    Text("Signal \(item.rssi) dBm").font(.caption2).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Text("Connect")
                                    .font(.caption.bold())
                                    .padding(.horizontal, 10)
                                    .padding(.vertical, 5)
                                    .background(jblOrange)
                                    .foregroundStyle(.white)
                                    .clipShape(Capsule())
                            }
                            .padding(10)
                            .background(iosCard2)
                            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
        .padding(16)
        .background(iosCard)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    private var quickModesCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("ONE-TAP SOUND MODES")
                .font(.caption.weight(.bold))
                .foregroundStyle(.secondary)

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 10) {
                modeTile(
                    title: "Thumpy BT",
                    subtitle: "Clean headroom • -2/-6 dB",
                    icon: "antenna.radiowaves.left.and.right",
                    tint: jblOrange
                ) {
                    ble.optimize(auxMode: false)
                }

                modeTile(
                    title: "Thumpy AUX",
                    subtitle: "3.5mm gain boost • +5 dB",
                    icon: "cable.coaxial",
                    tint: iosBlue
                ) {
                    ble.optimize(auxMode: true)
                }

                modeTile(
                    title: "Heavy Bass",
                    subtitle: "+8.5 dB sub • All-rounder",
                    icon: "speaker.wave.3.fill",
                    tint: jblAmber
                ) {
                    ble.applyOutputEqCurve(EonTables.allRounderBassBands, enable: true, name: "All-Rounder Heavy Bass")
                }

                modeTile(
                    title: "Flat / Studio",
                    subtitle: "Neutral response • 0 dB",
                    icon: "waveform",
                    tint: .gray
                ) {
                    ble.applyOutputEqCurve(EonTables.flatBands, enable: true, name: "Flat EQ")
                }
            }
            .disabled(!ble.isConnected)
            .opacity(ble.isConnected ? 1 : 0.55)
        }
        .padding(16)
        .background(iosCard)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    private func modeTile(title: String, subtitle: String, icon: String, tint: Color, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 6) {
                Image(systemName: icon)
                    .font(.title3)
                    .foregroundStyle(tint)
                Text(title)
                    .font(.subheadline.bold())
                    .foregroundStyle(.primary)
                Text(subtitle)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
            .background(iosCard2)
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        }
        .buttonStyle(.plain)
    }

    private var liveOverviewCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("LIVE CHANNELS")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.secondary)
                Spacer()
                Text(ble.state.ch4SourceAux ? "CH4: 3.5mm AUX" : "CH4: Bluetooth")
                    .font(.caption2.bold())
                    .padding(.horizontal, 8)
                    .padding(.vertical, 3)
                    .background(iosBlue.opacity(0.2))
                    .foregroundStyle(iosBlue)
                    .clipShape(Capsule())
            }

            ForEach(0..<4, id: \.self) { i in
                let info = i == 3 ? (ble.state.ch4SourceAux ? "AUX" : "BT") : (i < 2 ? (ble.state.micLine[i] == 1 ? "Line" : "Mic") : "Inst")
                HStack {
                    Text("CH\(i + 1)")
                        .font(.subheadline.bold())
                        .frame(width: 40, alignment: .leading)
                    Text(info)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .frame(width: 44, alignment: .leading)
                    Spacer()
                    Text("B \(SpeakerState.toneDbString(ble.state.chBass[i]))")
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                    Text(ble.state.channelMutes[i] ? "MUTED" : ble.state.channelDbString(i))
                        .font(.subheadline.monospacedDigit().bold())
                        .foregroundStyle(ble.state.channelMutes[i] ? .red : .primary)
                        .frame(width: 72, alignment: .trailing)
                }
                .padding(.vertical, 4)
                if i < 3 { Divider() }
            }
        }
        .padding(16)
        .background(iosCard)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    private var telemetryLogCard: some View {
        DisclosureGroup("Live Event Log (\(ble.logs.count))", isExpanded: $showLogs) {
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Spacer()
                    Button("Clear") { ble.logs.removeAll() }
                        .font(.caption)
                        .foregroundStyle(jblOrange)
                }
                if ble.logs.isEmpty {
                    Text("No events yet.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                } else {
                    ForEach(Array(ble.logs.suffix(16).enumerated()), id: \.offset) { _, line in
                        Text(line)
                            .font(.caption2.monospaced())
                            .foregroundStyle(.secondary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
            }
            .padding(.top, 6)
        }
        .padding(16)
        .background(iosCard)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
}

// MARK: - Tab 2: Easy Mixer & Channel Detail

struct MixerView: View {
    @EnvironmentObject var ble: EonBleManager

    var body: some View {
        NavigationStack {
            List {
                Section {
                    faderCard(
                        title: "Master Out",
                        subtitle: ble.state.systemLocked ? "Hardware Knobs Locked" : "Main Output Level",
                        dbText: ble.state.masterDbString(),
                        stepVal: ble.state.masterVol,
                        isMuted: ble.state.masterMute,
                        accent: jblOrange,
                        onChange: { ble.setMasterVolume($0) },
                        onToggleMute: { ble.setMasterMute(!ble.state.masterMute) }
                    )
                } header: {
                    Text("Master Volume")
                }

                Section {
                    ForEach(0..<4, id: \.self) { i in
                        let names = ["CH1 • Mic / Line", "CH2 • Mic / Line", "CH3 • Line / Guitar", "CH4 • BT / 3.5mm AUX"]
                        VStack(spacing: 10) {
                            faderCard(
                                title: names[i],
                                subtitle: i == 3 ? (ble.state.ch4SourceAux ? "Analog AUX Active" : "Bluetooth Audio Active") : (i < 2 ? (ble.state.micLine[i] == 1 ? "Line Mode" : "Mic Mode") : "Instrument / Line"),
                                dbText: ble.state.channelDbString(i),
                                stepVal: ble.state.channelVols[i],
                                isMuted: ble.state.channelMutes[i],
                                accent: i == 3 ? iosBlue : jblOrange,
                                onChange: { ble.setChannelVolume(i + 1, index: $0) },
                                onToggleMute: { ble.setChannelMute(i + 1, muted: !ble.state.channelMutes[i]) }
                            )

                            DisclosureGroup("Tone, EQ & Input Options") {
                                channelExtras(chIndex: i)
                                    .padding(.top, 8)
                            }
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        }
                        .padding(.vertical, 4)
                    }
                } header: {
                    Text("Input Channels")
                }
            }
            .listStyle(.insetGrouped)
            .navigationTitle("Mixer")
        }
    }

    private func faderCard(
        title: String,
        subtitle: String,
        dbText: String,
        stepVal: Int,
        isMuted: Bool,
        accent: Color,
        onChange: @escaping (Int) -> Void,
        onToggleMute: @escaping () -> Void
    ) -> some View {
        VStack(spacing: 8) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(title).font(.headline)
                    Text(subtitle).font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Text(dbText)
                    .font(.subheadline.monospacedDigit().bold())
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background(iosCard2)
                    .foregroundStyle(isMuted ? .secondary : accent)
                    .clipShape(Capsule())

                Button(isMuted ? "MUTED" : "MUTE", action: onToggleMute)
                    .font(.caption.bold())
                    .buttonStyle(.borderedProminent)
                    .tint(isMuted ? .red : iosCard2)
            }

            HStack(spacing: 10) {
                Button { onChange(max(0, stepVal - 1)) } label: {
                    Image(systemName: "minus.circle.fill").font(.title3).foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)

                Slider(
                    value: Binding(get: { Double(stepVal) }, set: { onChange(Int($0)) }),
                    in: 0...32,
                    step: 1
                )
                .tint(accent)

                Button { onChange(min(32, stepVal + 1)) } label: {
                    Image(systemName: "plus.circle.fill").font(.title3).foregroundStyle(accent)
                }
                .buttonStyle(.plain)
            }
        }
    }

    @ViewBuilder
    private func channelExtras(chIndex: Int) -> some View {
        VStack(spacing: 10) {
            if chIndex == 3 {
                Picker("CH4 Input", selection: Binding(
                    get: { ble.state.ch4SourceAux ? 1 : 0 },
                    set: { ble.setCh4Source(aux: $0 == 1) }
                )) {
                    Text("Bluetooth").tag(0)
                    Text("3.5mm AUX").tag(1)
                }
                .pickerStyle(.segmented)
            }

            if chIndex < 2 {
                Picker("Sensitivity", selection: Binding(
                    get: { ble.state.micLine[chIndex] },
                    set: { ble.setMicLine(chIndex + 1, line: $0 == 1) }
                )) {
                    Text("Mic").tag(0)
                    Text("Line").tag(1)
                }
                .pickerStyle(.segmented)

                Toggle("+48V Phantom Power (Condenser Mics)", isOn: Binding(
                    get: { ble.state.phantom[chIndex] },
                    set: { ble.setPhantom(chIndex + 1, enabled: $0) }
                ))
                .font(.caption)
                .tint(jblAmber)
            }

            HStack {
                Text("Bass \(SpeakerState.toneDbString(ble.state.chBass[chIndex]))")
                    .font(.caption.monospacedDigit())
                    .frame(width: 96, alignment: .leading)
                Slider(value: Binding(
                    get: { Double(ble.state.chBass[chIndex] - 5) * 1.8 },
                    set: { ble.setChannelTone(ch1to4: chIndex + 1, isTreble: false, dbValue: $0) }
                ), in: -9...9, step: 1.8)
                .tint(jblOrange)
            }

            HStack {
                Text("Treble \(SpeakerState.toneDbString(ble.state.chTreble[chIndex]))")
                    .font(.caption.monospacedDigit())
                    .frame(width: 96, alignment: .leading)
                Slider(value: Binding(
                    get: { Double(ble.state.chTreble[chIndex] - 5) * 1.8 },
                    set: { ble.setChannelTone(ch1to4: chIndex + 1, isTreble: true, dbValue: $0) }
                ), in: -9...9, step: 1.8)
                .tint(iosBlue)
            }

            Toggle("Channel EQ Enabled", isOn: Binding(
                get: { ble.state.chEqEnabled[chIndex] },
                set: { ble.setChannelEqEnabled(chIndex + 1, enabled: $0) }
            ))
            .font(.caption)
            .tint(iosGreen)

            Picker("Channel Preset", selection: Binding(
                get: { ble.state.chEqPresets[chIndex] },
                set: { ble.setChannelEqPreset(chIndex + 1, presetIndex: $0) }
            )) {
                ForEach(0..<EonTables.channelEqPresets.count, id: \.self) { pIdx in
                    Text(EonTables.channelEqPresets[pIdx]).tag(pIdx)
                }
            }
            .font(.caption)

            if chIndex < 3 {
                HStack(spacing: 8) {
                    fxMiniSlider(label: "Rev", val: ble.state.fxSends[chIndex][0]) { ble.setFxSend(chIndex + 1, effectIndex: 0, level: $0) }
                    fxMiniSlider(label: "Cho", val: ble.state.fxSends[chIndex][1]) { ble.setFxSend(chIndex + 1, effectIndex: 1, level: $0) }
                    fxMiniSlider(label: "Dly", val: ble.state.fxSends[chIndex][2]) { ble.setFxSend(chIndex + 1, effectIndex: 2, level: $0) }
                }
            } else {
                Button("Flatten CH4 Tone (0 dB)") {
                    ble.setChannelTone(ch1to4: 4, isTreble: false, dbValue: 0.0)
                    ble.setChannelTone(ch1to4: 4, isTreble: true, dbValue: 0.0)
                }
                .font(.caption.bold())
                .foregroundStyle(jblOrange)
            }
        }
    }

    private func fxMiniSlider(label: String, val: Int, onChange: @escaping (Int) -> Void) -> some View {
        VStack(spacing: 2) {
            Text("\(label) \(val)").font(.caption2.monospacedDigit()).foregroundStyle(.secondary)
            Slider(value: Binding(get: { Double(val) }, set: { onChange(Int($0)) }), in: 0...32, step: 1)
                .tint(iosBlue)
        }
    }
}

// MARK: - Tab 3: 8-Band Output EQ

struct OutputEqView: View {
    @EnvironmentObject var ble: EonBleManager

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    VStack(spacing: 12) {
                        Toggle("8-Band Output EQ", isOn: Binding(
                            get: { ble.state.eqEnabled },
                            set: { ble.setOutputEqEnabled($0) }
                        ))
                        .font(.headline)
                        .tint(iosGreen)

                        HStack {
                            Text("Speaker Preset").foregroundStyle(.secondary)
                            Spacer()
                            Picker("Preset", selection: Binding(
                                get: { ble.state.eqPreset },
                                set: { ble.setOutputEqPreset($0) }
                            )) {
                                ForEach(0..<EonTables.outputEqPresets.count, id: \.self) { idx in
                                    Text(EonTables.outputEqPresets[idx]).tag(idx)
                                }
                            }
                            .pickerStyle(.menu)
                            .tint(jblOrange)
                        }

                        ScrollView(.horizontal, showsIndicators: false) {
                            HStack(spacing: 8) {
                                Button("Thumpy Clean") {
                                    ble.applyOutputEqCurve(EonTables.deepBassBands, enable: true, name: "Thumpy Clean Headroom")
                                }
                                .buttonStyle(.borderedProminent)
                                .tint(jblOrange)

                                Button("All-Rounder Bass") {
                                    ble.applyOutputEqCurve(EonTables.allRounderBassBands, enable: true, name: "All-Rounder Bass")
                                }
                                .buttonStyle(.borderedProminent)
                                .tint(jblAmber)

                                Button("Pure Heavy Bass") {
                                    ble.applyOutputEqCurve(EonTables.pureHeavyBassBands, enable: true, name: "Pure Heavy Bass")
                                }
                                .buttonStyle(.bordered)

                                Button("Flat") {
                                    ble.applyOutputEqCurve(EonTables.flatBands, enable: ble.state.eqEnabled, name: "Flat")
                                }
                                .buttonStyle(.bordered)
                            }
                        }
                    }
                    .padding(16)
                    .background(iosCard)
                    .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))

                    eqCurveCanvas
                        .frame(height: 185)
                        .padding(10)
                        .background(iosCard)
                        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))

                    ForEach(0..<8, id: \.self) { idx in
                        let b = ble.state.eqBands[idx]
                        VStack(spacing: 8) {
                            HStack {
                                Text("Band \(idx + 1)")
                                    .font(.subheadline.bold())
                                    .foregroundStyle(jblOrange)
                                Spacer()
                                Text("\(b.freqHz) Hz  •  \(String(format: "%+.1f", b.gainDb)) dB  •  Q \(String(format: "%.2f", b.q))")
                                    .font(.caption.monospacedDigit().bold())
                            }

                            HStack {
                                Text("Gain").font(.caption).foregroundStyle(.secondary).frame(width: 40, alignment: .leading)
                                Slider(value: Binding(
                                    get: { ble.state.eqBands[idx].gainDb },
                                    set: { val in
                                        var upd = ble.state.eqBands[idx]
                                        upd.gainDb = (val * 2).rounded() / 2
                                        ble.sendOutputEqBand(upd)
                                    }
                                ), in: -9.0...9.0, step: 0.5)
                                .tint(jblOrange)
                            }

                            HStack(spacing: 12) {
                                Stepper("Freq: \(b.freqHz) Hz", value: Binding(
                                    get: { ble.state.eqBands[idx].freqHz },
                                    set: { val in
                                        var upd = ble.state.eqBands[idx]
                                        upd.freqHz = val
                                        ble.sendOutputEqBand(upd)
                                    }
                                ), in: 20...20000, step: b.freqHz < 300 ? 5 : 50)
                                .font(.caption)

                                Stepper("Q: \(String(format: "%.1f", b.q))", value: Binding(
                                    get: { ble.state.eqBands[idx].q },
                                    set: { val in
                                        var upd = ble.state.eqBands[idx]
                                        upd.q = (val * 10).rounded() / 10
                                        ble.sendOutputEqBand(upd)
                                    }
                                ), in: 0.2...16.0, step: 0.1)
                                .font(.caption)
                            }
                        }
                        .padding(14)
                        .background(iosCard)
                        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
                    }
                }
                .padding()
            }
            .background(iosBg.ignoresSafeArea())
            .navigationTitle("Output EQ")
        }
    }

    private var eqCurveCanvas: some View {
        Canvas { ctx, size in
            let w = size.width
            let h = size.height
            let lmin = log10(20.0)
            let lmax = log10(20000.0)

            for db in [-6.0, 0.0, 6.0] {
                let y = ((12.0 - db) / 24.0) * h
                var line = Path()
                line.move(to: CGPoint(x: 0, y: y))
                line.addLine(to: CGPoint(x: w, y: y))
                ctx.stroke(line, with: .color(db == 0 ? .white.opacity(0.25) : .white.opacity(0.08)), lineWidth: 1)
            }

            var curve = Path()
            var fillPath = Path()
            for step in 0...120 {
                let t = Double(step) / 120.0
                let freq = pow(10.0, lmin + t * (lmax - lmin))
                let total = ble.state.eqBands.reduce(0.0) { $0 + EonCodec.peakingEqResponseDb(freqHz: freq, band: $1) }
                let clamped = max(-12.0, min(12.0, total))
                let x = t * w
                let y = ((12.0 - clamped) / 24.0) * h
                if step == 0 {
                    curve.move(to: CGPoint(x: x, y: y))
                    fillPath.move(to: CGPoint(x: x, y: h * 0.5))
                    fillPath.addLine(to: CGPoint(x: x, y: y))
                } else {
                    curve.addLine(to: CGPoint(x: x, y: y))
                    fillPath.addLine(to: CGPoint(x: x, y: y))
                }
            }
            fillPath.addLine(to: CGPoint(x: w, y: h * 0.5))
            fillPath.closeSubpath()

            ctx.fill(fillPath, with: .linearGradient(Gradient(colors: [jblOrange.opacity(0.32), .clear]), startPoint: .zero, endPoint: CGPoint(x: 0, y: h)))
            ctx.stroke(curve, with: .color(jblOrange), lineWidth: 2.5)
        }
    }
}

// MARK: - Tab 4: FX, Ducking, Lock & Sync

struct ProSettingsView: View {
    @EnvironmentObject var ble: EonBleManager

    var body: some View {
        NavigationStack {
            Form {
                Section("Voiceover Ducking") {
                    Toggle("Enable Ducking (Keep OFF for music bass)", isOn: Binding(
                        get: { ble.state.duckingEnabled },
                        set: { ble.setDucking(enabled: $0) }
                    ))
                    .tint(jblOrange)

                    Stepper("Sensitivity Threshold: \(ble.state.duckingThreshold)", value: Binding(
                        get: { ble.state.duckingThreshold },
                        set: { ble.setDuckingThreshold($0) }
                    ), in: 0...10)

                    Stepper("Ducking Depth Range: -\(ble.state.duckingRange) dB", value: Binding(
                        get: { ble.state.duckingRange },
                        set: { ble.setDuckingRange($0) }
                    ), in: 0...80, step: 5)

                    Stepper("Release Time: \(ble.state.duckingRelease * 10) ms", value: Binding(
                        get: { ble.state.duckingRelease },
                        set: { ble.setDuckingRelease($0) }
                    ), in: 1...200, step: 5)

                    HStack {
                        Text("Trigger Sensors").foregroundStyle(.secondary)
                        Spacer()
                        ForEach(0..<3, id: \.self) { i in
                            Toggle("CH\(i + 1)", isOn: Binding(
                                get: { ble.state.duckingSensors[i] },
                                set: { ble.setDuckingSensor(i + 1, enabled: $0) }
                            ))
                            .toggleStyle(.button)
                            .tint(jblOrange)
                        }
                    }
                }

                Section("Master FX") {
                    let fxDb = EonTables.fxDb[max(0, min(32, ble.state.fxReturn))]
                    HStack {
                        Text("FX Return")
                        Spacer()
                        Text(fxDb <= -100 ? "-inf dB" : "\(fxDb) dB").monospacedDigit().foregroundStyle(iosBlue)
                    }
                    Slider(value: Binding(
                        get: { Double(ble.state.fxReturn) },
                        set: { ble.setFxReturn(Int($0)) }
                    ), in: 0...32, step: 1)
                    .tint(iosBlue)

                    Button("Zero All CH1–CH3 FX Sends", role: .destructive) {
                        ble.zeroAllFxSends()
                    }
                }

                Section("Speaker Hardware & Sync") {
                    Toggle("System Lock (Lock physical dials)", isOn: Binding(
                        get: { ble.state.systemLocked },
                        set: { ble.setSystemLock($0) }
                    ))
                    .tint(jblAmber)

                    Button {
                        ble.locateSpeaker()
                    } label: {
                        Label("Locate Speaker (Flash LEDs)", systemImage: "light.beacon.max.fill")
                    }

                    Picker("Live Auto-Sync", selection: Binding(
                        get: { ble.autoSyncSeconds },
                        set: { ble.setAutoSync(seconds: $0) }
                    )) {
                        Text("Off (Notify Only)").tag(0.0)
                        Text("Every 1s").tag(1.0)
                        Text("Every 2s").tag(2.0)
                        Text("Every 5s").tag(5.0)
                    }
                }
            }
            .navigationTitle("FX & Pro")
        }
    }
}
