function [num, den, Ry, Rd] = fls_solve_model(A, y, power, noise)
%FLS_SOLVE_MODEL  For R = A*diag(power)*A' + diag(noise):
%   num = A'*R^-1*y, den = diag(A'*R^-1*A), Ry = R^-1*y and Rd = diag(R^-1).
Ri = inv((A .* power.') * A' + diag(noise));
Ry = Ri * y;
Rd = real(diag(Ri));
num = A' * Ry;
den = max(real(sum(conj(A) .* (Ri * A), 1)).', 1e-300);
end
