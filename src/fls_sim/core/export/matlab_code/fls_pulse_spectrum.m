function S = fls_pulse_spectrum(pulse, f)
%FLS_PULSE_SPECTRUM  Spectrum of the transmitted pulse, with time measured from mid-pulse.
Tp = pulse.duration;
span = max([abs(f(:) - pulse.f_start); abs(f(:) - pulse.f_stop); abs(pulse.f_stop - pulse.f_start); 1 / Tp]);
n = 2 * ceil(20 * span * Tp) + 200;                    % even number of Simpson intervals
x = linspace(0, Tp, n + 1);
w = 2 * ones(1, n + 1);  w(2:2:end) = 4;  w([1 end]) = 1;  w = w * (Tp / n / 3);

switch pulse.kind
    case 'cw'
        phase = 2 * pi * pulse.f0 * x;
    case 'lfm'
        k = (pulse.f_stop - pulse.f_start) / Tp;
        phase = 2 * pi * (pulse.f_start * x + k * x.^2 / 2);
    case 'hfm'
        k = (1 / pulse.f_stop - 1 / pulse.f_start) / Tp;
        phase = 2 * pi / k * log1p(k * pulse.f_start * x);
end
a = ones(1, n + 1);
ramp = pulse.taper * Tp / 2;                           % cosine taper at both ends
if ramp > 0
    edge = min(x, Tp - x);
    in = edge < ramp;
    a(in) = (1 - cos(pi * edge(in) / ramp)) / 2;
end

g = (a .* w .* exp(1i * phase)).';
t = x - Tp / 2;
S = complex(zeros(size(f)));
for i = 1:500:numel(f)                                 % in blocks to save memory
    k = i:min(i + 499, numel(f));
    S(k) = exp(-2i * pi * (f(k).' * t)) * g;
end
end
