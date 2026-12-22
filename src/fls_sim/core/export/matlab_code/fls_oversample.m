function [z, rate] = fls_oversample(spec, comp)
%FLS_OVERSAMPLE  Time samples (samples x channels) of band-limited spectra (channels x frequencies).
df = comp.offsets(2) - comp.offsets(1);
k = round(comp.offsets / df);
n = ceil(16 * 0.5 * (comp.offsets(end) - comp.offsets(1)) / df);
while max(factor(n)) > 7, n = n + 1; end
buf = complex(zeros(n, size(spec, 1)));
buf(mod(k, n) + 1, :) = (spec .* exp(2i * pi * comp.offsets * comp.half_pulse)).';
z = ifft(buf, [], 1) * n;
rate = n * df;
end
