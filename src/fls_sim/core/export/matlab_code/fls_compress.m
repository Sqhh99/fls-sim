function comp = fls_compress(d, s)
%FLS_COMPRESS  Undo the receiver, then compress the pulse.
%   An echo of peak pressure A (uPa) that arrives at time tau gives a peak of
%   A * exp(-2i*pi*f_ref*(tau + Tp/2)) at time tau.
%   comp.z (samples x elements) starts at t = 0 with rate comp.rate; comp.spec is its spectrum.
p = s.pulse;  fs = d.fs;
B = abs(p.f_stop - p.f_start);
half = min([B / 2 + max(0.15 * B, 12 / p.duration), 0.95 * p.f0, 0.98 * (fs / 2 - p.f0)]);
n = size(d.volts, 2) + ceil(2 * p.duration * fs);
while max(factor(n)) > 5, n = n + 1; end               % a length that is fast to transform
k_ref = round(p.f0 * n / fs);
k = -floor(half * n / fs):floor(half * n / fs);
offsets = k * fs / n;
f_ref = k_ref * fs / n;
f = f_ref + offsets;

% Bandpass filter of the receiver as second-order sections [b0 b1 b2 a0 a1 a2].
H = ones(size(f));
q = exp(-2i * pi * f / fs);
for i = 1:size(s.bandpass_sos, 1)
    c = s.bandpass_sos(i, :);
    H = H .* (c(1) + c(2) * q + c(3) * q.^2) ./ (c(4) + c(5) * q + c(6) * q.^2);
end
undo = zeros(size(f));
ok = abs(H) > 0.05;
undo(ok) = 1 ./ H(ok) / s.volts_per_upa;

% Matched filter with unit gain for the transmitted pulse.
ref = fls_pulse_spectrum(p, f);
win = fls_range_window(s, f);
filter = conj(ref) .* win / sum(abs(ref).^2 .* win);

gain = 10.^(-d.tvg_db / 20);                           % removes the time-varying gain
V = fft(d.volts .* gain, n, 2) * (2 / fs);
comp.spec = V(:, k_ref + k + 1) .* undo .* filter;
comp.offsets = offsets;
comp.f_ref = f_ref;
comp.half_pulse = p.duration / 2;
[comp.z, comp.rate] = fls_oversample(comp.spec, comp);
end
