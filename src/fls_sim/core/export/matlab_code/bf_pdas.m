function y = bf_pdas(x, ~, p)
%BF_PDAS  p-th root delay and sum.
%   Polichetti et al., Applied Sciences 8, 2018.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.pdas_root          1 leaves the plain sum
m = mean(fls_root(x, p.pdas_root), 2);
y = m .* abs(m).^(p.pdas_root - 1);
end
