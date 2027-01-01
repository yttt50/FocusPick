import os

import cv2 as cv

os.environ["OMP_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
cv.setNumThreads(2)
cv.ocl.setUseOpenCL(False)
