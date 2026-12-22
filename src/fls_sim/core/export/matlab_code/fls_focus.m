function x = fls_focus(comp, s, r, u)
%FLS_FOCUS  Element samples (ranges x elements) after the exact delays for one beam.
%   An echo from an image point has the same complex value in every element.
[N, M] = size(comp.z);
tau = fls_delays(s, r, repmat(u, numel(r), 1));
q = tau * comp.rate;
n = floor(q);
ok = n >= 0 & n < N - 1;
n(~ok) = 0;
f = q - n;
i = n + 1 + (0:M - 1) * N;                             % linear index of the sample before tau
x = comp.z(i) .* (1 - f) + comp.z(i + 1) .* f;
x = x .* ok .* exp(2i * pi * mod(comp.f_ref * (tau + comp.half_pulse), 1));
end
