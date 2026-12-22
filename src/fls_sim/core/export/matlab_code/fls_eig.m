function [V, d] = fls_eig(R)
%FLS_EIG  Eigenvectors and eigenvalues of a Hermitian matrix in rising order.
[V, D] = eig((R + R') / 2);
[d, k] = sort(real(diag(D)));
V = V(:, k);
end
