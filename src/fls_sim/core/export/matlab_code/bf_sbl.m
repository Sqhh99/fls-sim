function s = bf_sbl(b, G, p)
%BF_SBL  Sparse Bayesian learning with a fixed noise power.
%   Tipping, J. Mach. Learn. Res. 1, 2001; Gerstoft et al., IEEE Signal Process. Lett. 23, 2016.
%   b  (beams x rows) delay-and-sum beams, one column per range
%   G  (beams x beams) response of the array, from fls_response
%   p.sbl_iterations
%   p.sbl_noise_db       noise relative to the mean power of a row
[T, A] = fls_whiten(G);
s = complex(zeros(size(b)));
for n = 1:size(b, 2)
    y = T * b(:, n);
    level = mean(abs(y).^2);
    if level == 0, continue, end
    noise = (10^(p.sbl_noise_db / 10) + 1e-9) * level * ones(size(y));
    gamma = abs(b(:, n)).^2;                           % echo power at every bearing
    for k = 1:p.sbl_iterations
        [num, den] = fls_solve_model(A, y, gamma, noise);
        gamma = gamma .* abs(num).^2 ./ den;
    end
    s(:, n) = gamma .* fls_solve_model(A, y, gamma, noise);     % posterior mean
end
end
