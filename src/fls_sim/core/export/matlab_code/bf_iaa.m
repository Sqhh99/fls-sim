function s = bf_iaa(b, G, p)
%BF_IAA  Iterative adaptive approach with estimated noise (IAA-APES-R).
%   Yardibi et al., IEEE Trans. Aerosp. Electron. Syst. 46, 2010.
%   b  (beams x rows) delay-and-sum beams, one column per range
%   G  (beams x beams) response of the array, from fls_response
%   p.iaa_iterations
[T, A] = fls_whiten(G);
s = complex(zeros(size(b)));
for n = 1:size(b, 2)
    y = T * b(:, n);
    level = mean(abs(y).^2);
    if level == 0, continue, end
    noise = (1e-2 + 1e-9) * level * ones(size(y));
    x = b(:, n);
    for k = 1:p.iaa_iterations
        [num, den, Ry, Rd] = fls_solve_model(A, y, abs(x).^2, noise);
        x = num ./ den;                                % weighted least squares at every bearing
        noise = (mean(abs(Ry ./ Rd).^2) + 1e-9 * level) * ones(size(y));
    end
    s(:, n) = x;
end
end
